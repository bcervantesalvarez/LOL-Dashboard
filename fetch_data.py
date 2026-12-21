"""Pull match and rank data from the Riot API and rebuild the dashboard data.

    python fetch_data.py          refresh from Riot (needs config.json and a key)
    python fetch_data.py --demo   build made-up sample data, no key needed

Raw matches are cached under data/cache, so each run only downloads games
it has not seen. Paths in messages are relative to this folder.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import demo_data
import stats
from riot_client import RiotAuthError, RiotClient, RiotError, RiotNotFound

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.json"
ENV_FILE = ROOT / ".env"
CACHE = ROOT / "data" / "cache"
MATCH_CACHE = CACHE / "matches"
ACCOUNT_CACHE = CACHE / "accounts.json"
RANK_HISTORY = CACHE / "rank-history.json"
DATA_JS = ROOT / "data" / "dashboard-data.js"
PAGE = ROOT / "dashboard.html"
SHARE_PAGE = ROOT / "share" / "LOL Dashboard.html"
DATA_TAG = '<script src="data/dashboard-data.js"></script>'
MAX_COLORS = 8

log = logging.getLogger("lol-dashboard")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def load_key() -> str:
    key = os.environ.get("RIOT_API_KEY", "").strip()
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "RIOT_API_KEY":
                key = value.strip().strip('"').strip("'")
    if not key or not key.startswith("RGAPI-"):
        raise SystemExit(
            "No Riot API key found. Create a file named .env in this folder with one line, "
            "RIOT_API_KEY= followed by your key (it starts with RGAPI-). See the README for where to get one."
        )
    return key


def load_config() -> dict[str, Any]:
    # A scheduled run has no config.json, so it passes the same JSON in the LOL_CONFIG environment variable.
    from_env = os.environ.get("LOL_CONFIG", "").strip()
    if from_env:
        try:
            config = json.loads(from_env)
        except json.JSONDecodeError as err:
            raise SystemExit(f"LOL_CONFIG is not valid JSON: {err}") from None
        if not isinstance(config, dict):
            raise SystemExit("LOL_CONFIG must be a JSON object like config.example.json.")
    elif not CONFIG.exists():
        raise SystemExit("config.json is missing. Copy config.example.json to config.json and edit it.")
    else:
        config = read_json(CONFIG, {})
    riot_ids = [str(p).strip() for p in config.get("players", []) if str(p).strip()]
    bad = [p for p in riot_ids if "#" not in p or p.startswith("#") or p.endswith("#")]
    if bad:
        raise SystemExit(f"These players need the full Riot ID as Name#TAG: {', '.join(bad)}")
    if not riot_ids or any(p.lower().startswith("yourname#") for p in riot_ids):
        raise SystemExit("Put your group's Riot IDs (Name#TAG) in the players list in config.json.")
    if len(riot_ids) > MAX_COLORS:
        log.warning("More than %d players: the extras share one gray on the charts.", MAX_COLORS)
    config["players"] = riot_ids
    config["platform"] = str(config.get("platform", "na1")).lower()
    config["matches_per_player"] = max(1, min(int(config.get("matches_per_player", 200)), 1000))
    return config


def latest_ddragon_version() -> str:
    try:
        with urllib.request.urlopen("https://ddragon.leagueoflegends.com/api/versions.json", timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))[0]
    except Exception:  # icons are a nicety; never fail the run over them
        return ""


def champion_names(version: str) -> dict[int, str]:
    """Numeric champion id -> Data Dragon name, for the mastery list."""
    if not version:
        return {}
    try:
        url = f"https://ddragon.leagueoflegends.com/cdn/{version}/data/en_US/champion.json"
        with urllib.request.urlopen(url, timeout=20) as r:
            return {int(c["key"]): c["id"] for c in json.loads(r.read().decode("utf-8"))["data"].values()}
    except Exception:
        return {}


def resolve_players(client: RiotClient, riot_ids: list[str]) -> list[dict[str, Any]]:
    accounts = read_json(ACCOUNT_CACHE, {})
    players = []
    for riot_id in riot_ids:
        cached = accounts.get(riot_id.lower())
        if not cached:
            name, _, tag = riot_id.rpartition("#")
            try:
                found = client.account_by_riot_id(name, tag)
            except RiotNotFound:
                raise SystemExit(
                    f"Riot has no account named {riot_id}. Check the spelling and the tag after the #."
                ) from None
            cached = {"puuid": found["puuid"], "name": found.get("gameName", name), "tag": found.get("tagLine", tag)}
            accounts[riot_id.lower()] = cached
            write_json(ACCOUNT_CACHE, accounts)
        players.append({"id": riot_id, **cached})
        log.info("Found %s#%s", cached["name"], cached["tag"])
    return players


def record_ranks(players: list[dict[str, Any]], now_ms: int) -> list[dict[str, Any]]:
    """Riot gives the current rank only, so keep our own history: one entry
    each time a player's rank or LP has changed since the last run."""
    history = read_json(RANK_HISTORY, [])
    last = {(h["id"].lower(), h["q"]): h["score"] for h in history}
    for player in players:
        for queue, rank in player["rank"].items():
            if rank and last.get((player["id"].lower(), queue)) != rank["score"]:
                history.append({"t": now_ms, "id": player["id"], "q": queue, "score": rank["score"]})
    write_json(RANK_HISTORY, history)
    return history


def download_matches(client: RiotClient, players: list[dict[str, Any]], per_player: int) -> None:
    MATCH_CACHE.mkdir(parents=True, exist_ok=True)
    wanted: dict[str, None] = {}
    for player in players:
        for match_id in client.match_ids(player["puuid"], per_player):
            wanted[match_id] = None
    missing = [m for m in wanted if not (MATCH_CACHE / f"{m}.json").exists()]
    log.info("%d games in range, %d new to download", len(wanted), len(missing))
    if len(missing) > 90:
        log.info("A development key allows 100 requests per 2 minutes, so this takes about %d minutes.",
                 round(len(missing) / 95 * 2) + 1)
    for n, match_id in enumerate(missing, 1):
        try:
            write_json(MATCH_CACHE / f"{match_id}.json", client.match(match_id))
        except RiotNotFound:
            log.warning("Riot no longer has game %s, skipped", match_id)
        if n % 20 == 0 or n == len(missing):
            log.info("Downloaded %d of %d", n, len(missing))


def cached_matches():
    for path in sorted(MATCH_CACHE.glob("*.json")):
        try:
            yield json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.warning("Unreadable cache file %s, delete it and run again", rel(path))


def publish(dataset: dict[str, Any]) -> None:
    payload = json.dumps(dataset, ensure_ascii=False, separators=(",", ":"))
    DATA_JS.parent.mkdir(parents=True, exist_ok=True)
    DATA_JS.write_text(f"window.LOL_DATA = {payload};\n", encoding="utf-8")
    log.info("Wrote %s (%d games)", rel(DATA_JS), dataset["meta"]["matchCount"])

    page = PAGE.read_text(encoding="utf-8")
    if DATA_TAG not in page:
        log.warning("Could not find the data tag in %s, so no single-file copy was made", rel(PAGE))
        return
    inline = "<script>window.LOL_DATA = " + payload.replace("</", "<\\/") + ";</script>"
    SHARE_PAGE.parent.mkdir(parents=True, exist_ok=True)
    SHARE_PAGE.write_text(page.replace(DATA_TAG, inline), encoding="utf-8")
    log.info("Wrote %s (one file you can send to the group)", rel(SHARE_PAGE))


def run_live() -> None:
    config = load_config()
    client = RiotClient(
        load_key(), config["platform"],
        on_wait=lambda s: log.info("Rate limit reached, waiting %d seconds", round(s)),
    )
    now_ms = int(time.time() * 1000)
    version = latest_ddragon_version()
    names = champion_names(version)
    players = resolve_players(client, config["players"])
    for player in players:
        player["rank"] = stats.rank_summary(client.league_entries(player["puuid"]))
        try:
            profile = client.summoner(player["puuid"])
            player["icon"], player["level"] = profile.get("profileIconId"), profile.get("summonerLevel")
        except RiotNotFound:  # the picture and level are decoration only
            player["icon"], player["level"] = None, None
        try:
            player["mastery"] = stats.mastery_summary(client.top_masteries(player["puuid"], 10), names)
        except RiotNotFound:
            player["mastery"] = []
    history = record_ranks(players, now_ms)
    download_matches(client, players, config["matches_per_player"])
    dataset = stats.build_dataset(
        players, cached_matches(), history,
        {"generatedAt": now_ms, "platform": config["platform"], "ddragon": version, "demo": False},
    )
    publish(dataset)


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the LoL dashboard data.")
    parser.add_argument("--demo", action="store_true", help="build made-up sample data instead of calling Riot")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    try:
        if args.demo:
            publish(demo_data.build(latest_ddragon_version()))
        else:
            run_live()
    except RiotAuthError as err:
        log.error("%s", err)
        return 2
    except RiotError as err:
        log.error("Riot API problem: %s", err)
        return 1
    log.info("Done. Open dashboard.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
