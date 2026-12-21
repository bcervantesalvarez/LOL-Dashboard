"""Pure functions that turn raw Riot match JSON into the compact rows the
dashboard reads. No network or file access here, so it is easy to test."""

from __future__ import annotations

from typing import Any, Iterable

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
DIVISIONS = {"IV": 0, "III": 1, "II": 2, "I": 3}
APEX_TIERS = {"MASTER", "GRANDMASTER", "CHALLENGER"}
APEX_BASE = len(TIERS) * 400

# queueId -> (label, group). Labels follow Riot's published queue list
# (static.developer.riotgames.com/docs/lol/queues.json), shortened.
QUEUES = {
    0: ("Custom", "other"),
    72: ("Snowdown Showdown", "other"), 73: ("Snowdown Showdown", "other"),
    75: ("Hexakill", "other"), 98: ("Hexakill", "other"),
    76: ("URF", "other"), 900: ("ARURF", "other"), 1010: ("Snow ARURF", "other"), 1900: ("URF", "other"),
    78: ("One for All: Mirror", "other"), 1020: ("One for All", "other"),
    83: ("Co-op vs AI URF", "bots"),
    100: ("ARAM", "aram"), 450: ("ARAM", "aram"), 720: ("ARAM Clash", "aram"), 2400: ("ARAM: Mayhem", "aram"),
    310: ("Nemesis", "other"), 313: ("Black Market Brawlers", "other"),
    317: ("Definitely Not Dominion", "other"), 325: ("All Random", "other"),
    400: ("Normal Draft", "normal"), 430: ("Normal Blind", "normal"),
    480: ("Swiftplay", "normal"), 490: ("Quickplay", "normal"),
    420: ("Ranked Solo", "solo"), 440: ("Ranked Flex", "flex"),
    600: ("Blood Hunt Assassin", "other"), 610: ("Dark Star: Singularity", "other"),
    700: ("Clash", "other"),
    820: ("Co-op vs AI", "bots"), 870: ("Co-op vs AI", "bots"), 880: ("Co-op vs AI", "bots"), 890: ("Co-op vs AI", "bots"),
    910: ("Ascension", "other"), 920: ("Legend of the Poro King", "other"), 940: ("Nexus Siege", "other"),
    950: ("Doom Bots", "bots"), 960: ("Doom Bots", "bots"),
    980: ("Star Guardian Invasion", "other"), 990: ("Star Guardian Invasion", "other"),
    1000: ("PROJECT: Hunters", "other"),
    1030: ("Odyssey Extraction", "other"), 1040: ("Odyssey Extraction", "other"), 1050: ("Odyssey Extraction", "other"),
    1060: ("Odyssey Extraction", "other"), 1070: ("Odyssey Extraction", "other"),
    1300: ("Nexus Blitz", "other"), 1400: ("Ultimate Spellbook", "other"),
    1700: ("Arena", "other"), 1710: ("Arena", "other"), 1750: ("Arena", "other"),
    1810: ("Swarm", "other"), 1820: ("Swarm", "other"), 1830: ("Swarm", "other"), 1840: ("Swarm", "other"),
    2000: ("Tutorial", "bots"), 2010: ("Tutorial", "bots"), 2020: ("Tutorial", "bots"),
    2300: ("Brawl", "other"),
}
# Used when Riot adds a queue id this table does not know yet.
MODE_NAMES = {
    "CLASSIC": "Summoner's Rift", "ARAM": "ARAM", "CHERRY": "Arena", "URF": "URF", "ARURF": "ARURF",
    "ONEFORALL": "One for All", "NEXUSBLITZ": "Nexus Blitz", "ULTBOOK": "Ultimate Spellbook",
    "STRAWBERRY": "Swarm", "SWIFTPLAY": "Swiftplay", "BRAWL": "Brawl", "TUTORIAL": "Tutorial",
}
RANK_QUEUES = {"RANKED_SOLO_5x5": "solo", "RANKED_FLEX_SR": "flex"}
REMAKE_SECONDS = 300


def ladder_score(tier: str, division: str, lp: int) -> int:
    """One number for a rank so it can be drawn on a line. Each tier spans
    400 points, each division 100. Master and above share one open-ended band."""
    tier = tier.upper()
    if tier in APEX_TIERS:
        return APEX_BASE + lp
    return TIERS.index(tier) * 400 + DIVISIONS[division.upper()] * 100 + lp


def rank_summary(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    """league-v4 entries -> {'solo': {...} | None, 'flex': {...} | None}."""
    out: dict[str, dict[str, Any] | None] = {"solo": None, "flex": None}
    for entry in entries:
        key = RANK_QUEUES.get(entry.get("queueType", ""))
        if not key:
            continue
        tier, division, lp = entry["tier"], entry.get("rank", "I"), int(entry.get("leaguePoints", 0))
        out[key] = {
            "tier": tier,
            "rank": division,
            "lp": lp,
            "wins": int(entry.get("wins", 0)),
            "losses": int(entry.get("losses", 0)),
            "score": ladder_score(tier, division, lp),
        }
    return out


def mastery_summary(entries: Iterable[dict[str, Any]], champion_names: dict[int, str]) -> list[dict[str, Any]]:
    """champion-mastery-v4 entries -> [{'champ', 'level', 'points', 'last'}], highest points first."""
    out = [
        {"champ": champion_names[int(e["championId"])], "level": int(e.get("championLevel", 0)),
         "points": int(e.get("championPoints", 0)), "last": int(e.get("lastPlayTime", 0))}
        for e in entries if int(e.get("championId", -1)) in champion_names
    ]
    return sorted(out, key=lambda m: -m["points"])


def queue_info(queue_id: int, game_mode: str) -> tuple[str, str]:
    if queue_id in QUEUES:
        return QUEUES[queue_id]
    label = MODE_NAMES.get(game_mode) or (game_mode or "Other").replace("_", " ").title()
    return (label, "aram" if game_mode == "ARAM" else "other")


def _duration_seconds(info: dict[str, Any]) -> int:
    # Older matches report milliseconds and have no gameEndTimestamp.
    duration = int(info.get("gameDuration", 0))
    return duration if "gameEndTimestamp" in info else duration // 1000


def summarize_match(match: dict[str, Any], player_index: dict[str, int]) -> dict[str, Any] | None:
    """Reduce one match to the rows for the tracked players.

    Returns None for remakes and for matches none of the tracked players
    are in. `player_index` maps puuid -> position in the players list.
    """
    info = match.get("info") or {}
    participants = info.get("participants") or []
    seconds = _duration_seconds(info)
    if seconds < REMAKE_SECONDS or any(p.get("gameEndedInEarlySurrender") for p in participants):
        return None

    queue_id = int(info.get("queueId", -1))
    label, group = queue_info(queue_id, info.get("gameMode", ""))

    def team_of(p: dict[str, Any]) -> int:
        # Arena splits the lobby into pairs; teamId alone is not the team there.
        sub = p.get("playerSubteamId")
        return int(sub) + 1000 if sub else int(p.get("teamId", 0))

    totals: dict[int, dict[str, int]] = {}
    for p in participants:
        t = totals.setdefault(team_of(p), {"k": 0, "d": 0, "dmg": 0, "gold": 0})
        t["k"] += int(p.get("kills", 0))
        t["d"] += int(p.get("deaths", 0))
        t["dmg"] += int(p.get("totalDamageDealtToChampions", 0))
        t["gold"] += int(p.get("goldEarned", 0))

    rows = []
    for p in participants:
        idx = player_index.get(p.get("puuid", ""))
        if idx is None:
            continue
        team = team_of(p)
        challenges = p.get("challenges") or {}
        rows.append({
            "p": idx,
            "team": team,
            "champ": p.get("championName", "Unknown"),
            "pos": p.get("teamPosition") or "",
            "win": bool(p.get("win")),
            "k": int(p.get("kills", 0)),
            "d": int(p.get("deaths", 0)),
            "a": int(p.get("assists", 0)),
            "cs": int(p.get("totalMinionsKilled", 0)) + int(p.get("neutralMinionsKilled", 0)),
            "gold": int(p.get("goldEarned", 0)),
            "dmg": int(p.get("totalDamageDealtToChampions", 0)),
            "taken": int(p.get("totalDamageTaken", 0)),
            "vis": int(p.get("visionScore", 0)),
            "lvl": int(p.get("champLevel", 0)),
            "tk": totals[team]["k"],
            "td": totals[team]["d"],
            "tdmg": totals[team]["dmg"],
            "tgold": totals[team]["gold"],
            "solo": int(challenges.get("soloKills", 0)),
            "fb": bool(p.get("firstBloodKill")),
            "dbl": int(p.get("doubleKills", 0)),
            "tri": int(p.get("tripleKills", 0)),
            "quad": int(p.get("quadraKills", 0)),
            "penta": int(p.get("pentaKills", 0)),
            "dead": int(p.get("totalTimeSpentDead", 0)),
            "pings": sum(int(v) for k, v in p.items() if k.endswith("Pings") and isinstance(v, int)),
            "obj": int(p.get("damageDealtToObjectives", 0)),
            "turrets": int(p.get("turretTakedowns", 0)),
            "pinks": int(p.get("visionWardsBoughtInGame", 0)),
            "wk": int(p.get("wardsKilled", 0)),
            "cc": int(p.get("timeCCingOthers", 0)),
            "heal": int(p.get("totalHealsOnTeammates", 0)) + int(p.get("totalDamageShieldedOnTeammates", 0)),
            "steals": int(p.get("objectivesStolen", 0)),
            "spree": int(p.get("largestKillingSpree", 0)),
            "cs10": round(float(challenges.get("laneMinionsFirst10Minutes", 0)) + float(challenges.get("jungleCsBefore10Minutes", 0))),
            "sshit": int(challenges.get("skillshotsHit", 0)),
            "ssdodge": int(challenges.get("skillshotsDodged", 0)),
        })
    if not rows:
        return None
    rows.sort(key=lambda r: r["p"])
    return {
        "id": match.get("metadata", {}).get("matchId", ""),
        "t": int(info.get("gameCreation", 0)),
        "dur": seconds,
        "q": label,
        "qg": group,
        "rows": rows,
    }


def build_dataset(
    players: list[dict[str, Any]],
    raw_matches: Iterable[dict[str, Any]],
    rank_history: list[dict[str, Any]],
    meta: dict[str, Any],
) -> dict[str, Any]:
    """players: [{'id', 'name', 'tag', 'puuid', 'rank'}] in display order."""
    index = {p["puuid"]: i for i, p in enumerate(players)}
    by_id = {p["id"].lower(): i for i, p in enumerate(players)}
    matches = [m for m in (summarize_match(raw, index) for raw in raw_matches) if m]
    matches.sort(key=lambda m: m["t"])
    history = [
        {"t": h["t"], "p": by_id[h["id"].lower()], "q": h["q"], "s": h["score"]}
        for h in rank_history
        if h["id"].lower() in by_id
    ]
    history.sort(key=lambda h: h["t"])
    return {
        "meta": {**meta, "matchCount": len(matches)},
        "players": [
            {"name": p["name"], "tag": p["tag"], "rank": p["rank"], "icon": p.get("icon"), "level": p.get("level"),
             "mastery": p.get("mastery", [])}
            for p in players
        ],
        "matches": matches,
        "rankHistory": history,
    }
