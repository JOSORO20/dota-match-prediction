import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fetch_data import is_usable_public_match
from fetch_match_details import extract_features
from feature_engineering import one_hot_heroes


def public_match(**overrides):
    match = {
        "match_id": 1,
        "duration": 1800,
        "lobby_type": 7,
        "game_mode": 1,
        "avg_rank_tier": 75,
        "radiant_team": [1, 2, 3, 4, 5],
        "dire_team": [6, 7, 8, 9, 10],
    }
    match.update(overrides)
    return match


def match_detail(players=None, **overrides):
    match = {
        "match_id": 1,
        "patch": 61,
        "duration": 1800,
        "lobby_type": 7,
        "game_mode": 1,
        "radiant_win": True,
        "players": players
        if players is not None
        else [
            {"hero_id": hero_id, "isRadiant": hero_id <= 5}
            for hero_id in range(1, 11)
        ],
    }
    match.update(overrides)
    return match


class MatchFilterTests(unittest.TestCase):
    def test_accepts_completed_ranked_divine_match_with_full_draft(self):
        self.assertTrue(is_usable_public_match(public_match()))

    def test_rejects_live_event_and_incomplete_draft(self):
        self.assertFalse(is_usable_public_match(public_match(duration=90)))
        self.assertFalse(is_usable_public_match(public_match(lobby_type=12)))
        self.assertFalse(is_usable_public_match(public_match(dire_team=[])))


class FeatureExtractionTests(unittest.TestCase):
    def test_rejects_partial_match_details(self):
        self.assertIsNone(extract_features(match_detail(players=[])))

    def test_missing_timeline_is_not_misrepresented_as_zero(self):
        result = extract_features(match_detail())
        assert result is not None
        self.assertIsNone(result["gold_diff_10min"])
        self.assertIsNone(result["xp_diff_10min"])

    def test_encodes_heroes_for_each_side(self):
        frame = pd.DataFrame(
            [{"radiant_heroes": [1, 2, 3, 4, 5], "dire_heroes": [6, 7, 8, 9, 10]}]
        )
        encoded = one_hot_heroes(frame)
        self.assertEqual(encoded.loc[0, "radiant_hero_1"], 1)
        self.assertEqual(encoded.loc[0, "dire_hero_1"], 0)
        self.assertEqual(encoded.loc[0, "dire_hero_10"], 1)


if __name__ == "__main__":
    unittest.main()
