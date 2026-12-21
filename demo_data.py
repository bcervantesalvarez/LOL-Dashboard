"""Made-up players and games so the dashboard can be looked at before a
Riot API key is set up. The dashboard shows a banner while this is loaded."""

from __future__ import annotations

import random
import time
from typing import Any

import stats

PLAYERS = [
    # name, skill (0-1), deaths bias, main position
    ("Baron Bait", 0.62, 1.25, "JUNGLE"),
    ("Ward Skipper", 0.50, 1.00, "BOTTOM"),
    ("Cannon Misser", 0.44, 0.90, "MIDDLE"),
    ("Flash On D", 0.55, 1.10, "TOP"),
    ("Tilt Proof", 0.48, 0.80, "UTILITY"),
]
CHAMPS = {
    "TOP": ["Garen", "Darius", "Sett", "Ornn", "Camille"],
    "JUNGLE": ["LeeSin", "Viego", "Amumu", "Nocturne", "Vi"],
    "MIDDLE": ["Ahri", "Yasuo", "Lux", "Syndra", "Zed"],
    "BOTTOM": ["Jinx", "Ezreal", "Kaisa", "Caitlyn", "MissFortune"],
    "UTILITY": ["Thresh", "Lulu", "Leona", "Nami", "Blitzcrank"],
}
QUEUE_MIX = [("Ranked Flex", "flex", 5), ("Ranked Solo", "solo", 3), ("Normal Draft", "normal", 3), ("ARAM", "aram", 2)]
DAY_MS = 86_400_000


def build(ddragon_version: str) -> dict[str, Any]:
    rng = random.Random(7)
    now = int(time.time() * 1000)
    matches = []
    for day in range(90, -1, -1):
        if rng.random() < 0.35:
            continue
        clock = now - day * DAY_MS - rng.randint(0, 5) * 3_600_000
        for game in range(rng.randint(1, 4)):
            label, group, _ = rng.choices(QUEUE_MIX, weights=[q[2] for q in QUEUE_MIX])[0]
            size = 1 if group == "solo" and rng.random() < 0.6 else rng.choice([2, 2, 3, 3, 4, 5])
            if group == "solo":
                size = min(size, 2)
            squad = sorted(rng.sample(range(len(PLAYERS)), size))
            minutes = rng.uniform(17, 24) if group == "aram" else rng.uniform(22, 41)
            team_skill = sum(PLAYERS[i][1] for i in squad) / size
            win = rng.random() < 0.18 + 0.62 * team_skill
            team_kills = rng.randint(22, 42) if win else rng.randint(12, 30)
            team_deaths = rng.randint(12, 28) if win else rng.randint(24, 44)
            team_damage = int(minutes * rng.uniform(2600, 3600)) * (2 if group == "aram" else 1)
            rows = []
            for i in squad:
                _, skill, death_bias, pos = PLAYERS[i]
                support = pos == "UTILITY"
                kills = max(0, round(team_kills * rng.uniform(0.08, 0.34) * (0.4 if support else 1) * (0.7 + skill)))
                deaths = max(0, round(team_deaths * rng.uniform(0.12, 0.28) * death_bias))
                assists = max(0, round(team_kills * rng.uniform(0.2, 0.55) * (1.3 if support else 1)))
                kills = min(kills, team_kills)
                cs_rate = 1.2 if support else rng.uniform(5.2, 8.4) * (0.75 + skill * 0.4)
                if group == "aram":
                    cs_rate = rng.uniform(1.5, 4)
                triple = 1 if kills >= 9 and rng.random() < 0.25 else 0
                rows.append({
                    "p": i, "team": 100, "champ": rng.choice(CHAMPS[pos]), "pos": "" if group == "aram" else pos,
                    "win": win, "k": kills, "d": deaths, "a": assists,
                    "cs": round(cs_rate * minutes), "gold": round(minutes * rng.uniform(300, 470) * (0.75 if support else 1)),
                    "dmg": round(team_damage * rng.uniform(0.12, 0.32) * (0.45 if support else 1) * (0.7 + skill * 0.6)),
                    "taken": round(minutes * rng.uniform(500, 1100)),
                    "vis": round(minutes * (rng.uniform(1.8, 3.0) if support else rng.uniform(0.4, 1.3)) * (0 if group == "aram" else 1)),
                    "lvl": min(18, round(minutes / 2.2) + 3), "tk": team_kills, "td": team_deaths, "tdmg": team_damage, "tgold": round(minutes * rng.uniform(1750, 2150)),
                    "solo": rng.randint(0, 3) if not support else 0, "fb": rng.random() < 0.1,
                    "dbl": rng.randint(0, 2) if kills >= 5 else 0, "tri": triple,
                    "quad": 1 if triple and rng.random() < 0.2 else 0,
                    "penta": 1 if triple and rng.random() < 0.05 else 0,
                    "dead": round(deaths * rng.uniform(18, 42)), "pings": rng.randint(8, 70) + (60 if i == 0 else 0),
                    "obj": round(minutes * rng.uniform(80, 520)), "turrets": rng.randint(0, 5), "pinks": rng.randint(0, 6 if support else 3),
                    "wk": rng.randint(0, 9), "cc": rng.randint(4, 45), "heal": rng.randint(2000, 14000) if support else rng.randint(0, 900),
                    "steals": 1 if rng.random() < 0.03 else 0, "spree": min(kills, rng.randint(0, 7)),
                    "cs10": 12 if support else rng.randint(52, 84), "sshit": rng.randint(5, 60), "ssdodge": rng.randint(5, 50),
                })
            matches.append({"id": f"DEMO_{len(matches) + 1}", "t": clock - (game + 1) * 2_700_000,
                            "dur": round(minutes * 60), "q": label, "qg": group, "rows": rows})
    matches.sort(key=lambda m: m["t"])

    players, history = [], []
    for i, (name, skill, _, _) in enumerate(PLAYERS):
        ranks = {}
        for queue, offset in (("solo", 0), ("flex", 120)):
            score = int(700 + skill * 1500) + offset
            for day in range(60, -1, -3):
                score = max(0, score + rng.randint(-45, 50))
                history.append({"t": now - day * DAY_MS, "p": i, "q": queue, "s": score})
            tier = stats.TIERS[min(score // 400, len(stats.TIERS) - 1)]
            division = ["IV", "III", "II", "I"][(score % 400) // 100]
            ranks[queue] = {"tier": tier, "rank": division, "lp": score % 100,
                            "wins": rng.randint(30, 90), "losses": rng.randint(30, 90), "score": score}
        players.append({"name": name, "tag": "DEMO", "rank": ranks, "icon": 7 + i * 5, "level": rng.randint(60, 400),
                        "mastery": [{"champ": c, "level": rng.randint(5, 30), "points": int(p), "last": now - rng.randint(1, 60) * DAY_MS}
                                    for c, p in zip(CHAMPS[PLAYERS[i][3]], sorted((rng.uniform(2e4, 6e5) for _ in range(5)), reverse=True))]})
    history.sort(key=lambda h: h["t"])
    return {
        "meta": {"generatedAt": now, "platform": "na1", "ddragon": ddragon_version, "demo": True, "matchCount": len(matches)},
        "players": players, "matches": matches, "rankHistory": history,
    }
