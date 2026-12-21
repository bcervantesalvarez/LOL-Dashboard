"""Pure functions that turn raw Riot match JSON into the compact rows the
dashboard reads. No network or file access here, so it is easy to test."""

from __future__ import annotations

from typing import Any, Iterable

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
DIVISIONS = {"IV": 0, "III": 1, "II": 2, "I": 3}
APEX_TIERS = {"MASTER", "GRANDMASTER", "CHALLENGER"}
APEX_BASE = len(TIERS) * 400

# queueId -> (label, filter group)
QUEUES = {
    420: ("Ranked Solo", "solo"),
    440: ("Ranked Flex", "flex"),
    400: ("Normal Draft", "normal"),
    430: ("Normal Blind", "normal"),
    480: ("Swiftplay", "normal"),
    490: ("Quickplay", "normal"),
    450: ("ARAM", "aram"),
    700: ("Clash", "other"),
    720: ("ARAM Clash", "aram"),
    900: ("URF", "other"),
    1900: ("URF", "other"),
    1020: ("One for All", "other"),
    1300: ("Nexus Blitz", "other"),
    1700: ("Arena", "other"),
    1710: ("Arena", "other"),
    0: ("Custom", "other"),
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


def queue_info(queue_id: int, game_mode: str) -> tuple[str, str]:
    if queue_id in QUEUES:
        return QUEUES[queue_id]
    if game_mode == "CHERRY":  # Riot's internal name for Arena; its queue ids change between runs
        return ("Arena", "other")
    label = (game_mode or "Other").replace("_", " ").title()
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
        t = totals.setdefault(team_of(p), {"k": 0, "d": 0, "dmg": 0})
        t["k"] += int(p.get("kills", 0))
        t["d"] += int(p.get("deaths", 0))
        t["dmg"] += int(p.get("totalDamageDealtToChampions", 0))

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
            "solo": int(challenges.get("soloKills", 0)),
            "fb": bool(p.get("firstBloodKill")),
            "dbl": int(p.get("doubleKills", 0)),
            "tri": int(p.get("tripleKills", 0)),
            "quad": int(p.get("quadraKills", 0)),
            "penta": int(p.get("pentaKills", 0)),
            "dead": int(p.get("totalTimeSpentDead", 0)),
            "pings": sum(int(v) for k, v in p.items() if k.endswith("Pings") and isinstance(v, int)),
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
        "players": [{"name": p["name"], "tag": p["tag"], "rank": p["rank"]} for p in players],
        "matches": matches,
        "rankHistory": history,
    }
