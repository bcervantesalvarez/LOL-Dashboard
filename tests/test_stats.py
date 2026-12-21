import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import demo_data  # noqa: E402
import stats  # noqa: E402


def participant(puuid, team, kills, deaths, assists, win, **extra):
    base = {
        "puuid": puuid, "teamId": team, "kills": kills, "deaths": deaths, "assists": assists, "win": win,
        "championName": "Garen", "teamPosition": "TOP", "totalMinionsKilled": 150, "neutralMinionsKilled": 10,
        "goldEarned": 11000, "totalDamageDealtToChampions": 20000, "totalDamageTaken": 18000,
        "visionScore": 22, "champLevel": 16, "totalTimeSpentDead": 120,
        "enemyMissingPings": 3, "onMyWayPings": 4, "challenges": {"soloKills": 2},
    }
    base.update(extra)
    return base


def match(participants, duration=1800, queue=420):
    return {
        "metadata": {"matchId": "NA1_1"},
        "info": {"gameCreation": 1_700_000_000_000, "gameDuration": duration, "gameEndTimestamp": 1,
                 "queueId": queue, "gameMode": "CLASSIC", "participants": participants},
    }


class LadderScore(unittest.TestCase):
    def test_orders_ranks(self):
        self.assertEqual(stats.ladder_score("IRON", "IV", 0), 0)
        self.assertEqual(stats.ladder_score("GOLD", "II", 45), 3 * 400 + 2 * 100 + 45)
        self.assertLess(stats.ladder_score("GOLD", "I", 99), stats.ladder_score("PLATINUM", "IV", 0))
        self.assertEqual(stats.ladder_score("MASTER", "I", 250), 2800 + 250)

    def test_rank_summary_picks_queues(self):
        out = stats.rank_summary([
            {"queueType": "RANKED_SOLO_5x5", "tier": "SILVER", "rank": "I", "leaguePoints": 10, "wins": 5, "losses": 4},
            {"queueType": "SOMETHING_ELSE", "tier": "GOLD", "rank": "I", "leaguePoints": 1},
        ])
        self.assertEqual(out["solo"]["score"], 2 * 400 + 300 + 10)
        self.assertIsNone(out["flex"])


class SummarizeMatch(unittest.TestCase):
    def test_team_totals_and_rows(self):
        raw = match([
            participant("me", 100, 5, 2, 7, True),
            participant("friend", 100, 3, 6, 4, True),
            participant("enemy", 200, 8, 8, 1, False),
        ])
        out = stats.summarize_match(raw, {"me": 0, "friend": 1})
        self.assertEqual((out["q"], out["qg"], out["dur"]), ("Ranked Solo", "solo", 1800))
        self.assertEqual([r["p"] for r in out["rows"]], [0, 1])
        me = out["rows"][0]
        self.assertEqual((me["tk"], me["td"], me["tdmg"], me["tgold"]), (8, 8, 40000, 22000))
        self.assertEqual((me["cs"], me["solo"], me["pings"]), (160, 2, 7))

    def test_skips_remakes_and_strangers(self):
        self.assertIsNone(stats.summarize_match(match([participant("me", 100, 0, 0, 0, False)], duration=200), {"me": 0}))
        early = match([participant("me", 100, 0, 0, 0, False, gameEndedInEarlySurrender=True)])
        self.assertIsNone(stats.summarize_match(early, {"me": 0}))
        self.assertIsNone(stats.summarize_match(match([participant("x", 100, 1, 1, 1, True)]), {"me": 0}))

    def test_old_matches_use_milliseconds(self):
        raw = match([participant("me", 100, 1, 1, 1, True)], duration=1_800_000)
        del raw["info"]["gameEndTimestamp"]
        self.assertEqual(stats.summarize_match(raw, {"me": 0})["dur"], 1800)

    def test_arena_uses_subteams(self):
        raw = match([
            participant("me", 100, 5, 1, 2, True, playerSubteamId=1),
            participant("other", 100, 9, 1, 2, False, playerSubteamId=2),
        ], queue=1700)
        self.assertEqual(stats.summarize_match(raw, {"me": 0})["rows"][0]["tk"], 5)


class QueueNames(unittest.TestCase):
    def test_unknown_arena_queue_is_named_arena(self):
        self.assertEqual(stats.queue_info(1750, "CHERRY"), ("Arena", "other"))
        self.assertEqual(stats.queue_info(9999, "ARAM"), ("ARAM", "aram"))
        self.assertEqual(stats.queue_info(9999, "SOME_NEW_MODE"), ("Some New Mode", "other"))
        self.assertEqual(stats.queue_info(2400, "KIWI"), ("ARAM: Mayhem", "aram"))
        self.assertEqual(stats.queue_info(1750, "CHERRY"), ("Arena", "other"))
        self.assertEqual(stats.queue_info(420, "CLASSIC"), ("Ranked Solo", "solo"))


class Mastery(unittest.TestCase):
    def test_names_and_orders_by_points(self):
        out = stats.mastery_summary(
            [{"championId": 1, "championLevel": 5, "championPoints": 100}, {"championId": 2, "championPoints": 900},
             {"championId": 999, "championPoints": 5000}],
            {1: "Annie", 2: "Olaf"},
        )
        self.assertEqual([(m["champ"], m["points"]) for m in out], [("Olaf", 900), ("Annie", 100)])


class BuildDataset(unittest.TestCase):
    def test_drops_private_ids_and_orders_games(self):
        players = [{"id": "Me#NA1", "name": "Me", "tag": "NA1", "puuid": "me", "rank": {"solo": None, "flex": None}}]
        late = match([participant("me", 100, 1, 1, 1, True)])
        early = match([participant("me", 100, 1, 1, 1, True)])
        early["info"]["gameCreation"] -= 1000
        history = [{"t": 5, "id": "me#na1", "q": "solo", "score": 900}, {"t": 1, "id": "Gone#NA1", "q": "solo", "score": 1}]
        out = stats.build_dataset(players, [late, early], history, {"demo": False})
        self.assertNotIn("puuid", out["players"][0])
        self.assertEqual(set(out["players"][0]), {"name", "tag", "rank", "icon", "level", "mastery"})
        self.assertLess(out["matches"][0]["t"], out["matches"][1]["t"])
        self.assertEqual(out["rankHistory"], [{"t": 5, "p": 0, "q": "solo", "s": 900}])

    def test_demo_data_has_the_same_shape(self):
        demo = demo_data.build("")
        real = stats.summarize_match(match([participant("me", 100, 1, 1, 1, True)]), {"me": 0})
        self.assertEqual(set(demo["matches"][0]["rows"][0]), set(real["rows"][0]))
        self.assertEqual(set(demo["matches"][0]), set(real))


if __name__ == "__main__":
    unittest.main()
