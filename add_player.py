"""Add players to the dashboard by Riot ID.

    python add_player.py "Name#TAG"              check with Riot, then add
    python add_player.py "Name#TAG" "Other#TAG"  several at once
    python add_player.py Name                    no tag: tries the server's default tag
    python add_player.py --remove "Name#TAG"     take a player off the list
    python add_player.py                         show the current list

A player is added only if Riot confirms the account exists. If any name is
not found, the list is left exactly as it was for that name and the command
ends with an error. Run fetch_data.py afterwards to pull their games.
"""

from __future__ import annotations

import argparse
import json
import sys

from fetch_data import ACCOUNT_CACHE, CONFIG, load_key, read_json, write_json
from riot_client import RiotAuthError, RiotClient, RiotError, RiotNotFound

DEFAULT_TAGS = {
    "na1": "NA1", "br1": "BR1", "la1": "LAN", "la2": "LAS", "euw1": "EUW", "eun1": "EUNE", "tr1": "TR1",
    "ru": "RU1", "me1": "ME1", "kr": "KR1", "jp1": "JP1", "oc1": "OCE", "sg2": "SG2", "tw2": "TW2",
    "vn2": "VN2", "ph2": "PH2", "th2": "TH2",
}


def save_config(config: dict) -> None:
    CONFIG.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def show(players: list[str]) -> None:
    print(f"Players on the dashboard ({len(players)}):")
    for n, riot_id in enumerate(players, 1):
        print(f"  {n}. {riot_id}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Add or remove dashboard players by Riot ID.")
    parser.add_argument("riot_ids", nargs="*", help='Riot IDs such as "Name#TAG"')
    parser.add_argument("--remove", action="store_true", help="remove the named players instead of adding them")
    args = parser.parse_args()

    if not CONFIG.exists():
        print("config.json is missing. Copy config.example.json to config.json first.")
        return 1
    config = read_json(CONFIG, {})
    players = [str(p).strip() for p in config.get("players", []) if str(p).strip()]
    if not args.riot_ids:
        show(players)
        if args.remove or not sys.stdin.isatty():
            return 0
        try:
            typed = input("\nRiot IDs to add, separated by commas (Enter to leave the list as it is): ")
        except EOFError:
            return 0
        args.riot_ids = [t for t in (part.strip() for part in typed.split(",")) if t]
        if not args.riot_ids:
            return 0

    if args.remove:
        wanted = {r.strip().lower() for r in args.riot_ids}
        kept = [p for p in players if p.lower() not in wanted]
        missing = wanted - {p.lower() for p in players}
        for name in sorted(missing):
            print(f"NOT ON THE LIST  {name}")
        if len(kept) != len(players):
            config["players"] = kept
            save_config(config)
            print(f"Removed {len(players) - len(kept)}. Their downloaded games stay in data/cache in case you add them back.")
        show(kept)
        return 1 if missing else 0

    platform = str(config.get("platform", "na1")).lower()
    try:
        client = RiotClient(load_key(), platform)
    except RiotError as err:
        print(f"ERROR  {err}")
        return 1
    accounts = read_json(ACCOUNT_CACHE, {})
    known = {a["puuid"]: riot_id for riot_id, a in accounts.items() if riot_id in {p.lower() for p in players}}
    added, failed = 0, 0
    for typed in args.riot_ids:
        typed = typed.strip()
        name, sep, tag = typed.rpartition("#")
        if not sep:
            name, tag = typed, DEFAULT_TAGS.get(platform, "NA1")
            print(f"No tag typed for '{typed}', trying {name}#{tag}")
        if not name or not tag:
            print(f"ERROR  '{typed}' is not a Riot ID. Type it as Name#TAG.")
            failed += 1
            continue
        try:
            found = client.account_by_riot_id(name, tag)
        except RiotNotFound:
            print(f"NOT FOUND  {name}#{tag}  Riot has no account with that name and tag. Nothing was added. "
                  "Check the spelling, and the tag after the # (it is often not the server name).")
            failed += 1
            continue
        except RiotAuthError as err:
            print(f"ERROR  {err}")
            return 2
        except RiotError as err:
            print(f"ERROR  Could not reach Riot to check {name}#{tag}: {err}")
            failed += 1
            continue
        riot_id = f'{found.get("gameName", name)}#{found.get("tagLine", tag)}'
        if found["puuid"] in known or riot_id.lower() in {p.lower() for p in players}:
            print(f"ALREADY ON THE LIST  {riot_id}")
            continue
        players.append(riot_id)
        known[found["puuid"]] = riot_id.lower()
        accounts[riot_id.lower()] = {"puuid": found["puuid"], "name": found.get("gameName", name), "tag": found.get("tagLine", tag)}
        config["players"] = players
        save_config(config)
        write_json(ACCOUNT_CACHE, accounts)
        print(f"ADDED  {riot_id}")
        added += 1

    show(players)
    if added:
        print("Now run:  python fetch_data.py")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
