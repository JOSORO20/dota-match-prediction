"""
Fetch and validate full OpenDota match details for public ranked matches.

Usage:
    python src/fetch_match_details.py --input data/raw/public_matches_XXXX.csv --limit 3000
"""

import argparse
import time
from pathlib import Path

import pandas as pd
import requests

from fetch_data import is_usable_public_match

BASE_URL = "https://api.opendota.com/api"
MIN_MATCH_DURATION = 600
RANKED_LOBBY = 7
BALANCED_GAME_MODES = {1, 2, 3, 4, 12, 16, 17, 22}


def fetch_match_detail(match_id: int) -> dict | None:
    """Fetch the full match detail object for one match_id."""
    url = f"{BASE_URL}/matches/{match_id}"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        print(f"  ! Failed to fetch match {match_id}: {e}")
        return None


def extract_features(match: dict | None) -> dict | None:
    """Extract a complete ranked draft and optional ten-minute features."""
    if not match or not isinstance(match.get("players"), list):
        return None
    if (
        match.get("duration", 0) < MIN_MATCH_DURATION
        or match.get("lobby_type") != RANKED_LOBBY
        or match.get("game_mode") not in BALANCED_GAME_MODES
        or match.get("patch") is None
        or not isinstance(match.get("radiant_win"), bool)
    ):
        return None

    radiant_heroes: list[int] = []
    dire_heroes: list[int] = []
    radiant_gold_10 = dire_gold_10 = 0
    radiant_xp_10 = dire_xp_10 = 0
    has_ten_minute_data = True

    for player in match["players"]:
        hero_id = player.get("hero_id")
        if not isinstance(hero_id, int) or hero_id <= 0:
            return None

        is_radiant = player.get("isRadiant", player.get("player_slot", 0) < 128)
        if not isinstance(is_radiant, bool):
            return None

        if is_radiant:
            radiant_heroes.append(hero_id)
        else:
            dire_heroes.append(hero_id)

        gold_t = player.get("gold_t") or []
        xp_t = player.get("xp_t") or []
        if len(gold_t) <= 10 or len(xp_t) <= 10:
            has_ten_minute_data = False
            continue

        if is_radiant:
            radiant_gold_10 += gold_t[10]
            radiant_xp_10 += xp_t[10]
        else:
            dire_gold_10 += gold_t[10]
            dire_xp_10 += xp_t[10]

    if (
        len(radiant_heroes) != 5
        or len(set(radiant_heroes)) != 5
        or len(dire_heroes) != 5
        or len(set(dire_heroes)) != 5
        or set(radiant_heroes).intersection(dire_heroes)
    ):
        return None

    return {
        "match_id": match.get("match_id"),
        "patch": match.get("patch"),
        "radiant_win": match["radiant_win"],
        "radiant_heroes": radiant_heroes,
        "dire_heroes": dire_heroes,
        "gold_diff_10min": radiant_gold_10 - dire_gold_10 if has_ten_minute_data else None,
        "xp_diff_10min": radiant_xp_10 - dire_xp_10 if has_ten_minute_data else None,
        "duration": match["duration"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch full OpenDota match details.")
    parser.add_argument("--input", type=str, required=True, help="Filtered CSV from fetch_data.py")
    parser.add_argument("--out", type=str, default="data/raw/details", help="Output directory")
    parser.add_argument("--limit", type=int, default=3000, help="Max number of usable matches to fetch")
    parser.add_argument("--min-rank", type=int, default=70, help="Minimum average rank tier")
    parser.add_argument("--max-rank", type=int, default=79, help="Maximum average rank tier")
    parser.add_argument("--pause", type=float, default=1.2, help="Seconds between API requests")
    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be greater than zero")
    if args.pause < 0:
        parser.error("--pause cannot be negative")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    matches = pd.read_csv(args.input)
    usable = matches[
        matches.apply(
            is_usable_public_match,
            axis=1,
            min_rank=args.min_rank,
            max_rank=args.max_rank,
        )
    ]
    match_ids = usable["match_id"].tolist()[: args.limit]
    print(f"Fetching details for {len(match_ids)} usable matches...")

    records = []
    skipped = 0
    for i, match_id in enumerate(match_ids, 1):
        features = extract_features(fetch_match_detail(match_id))
        if features:
            records.append(features)
        else:
            skipped += 1

        if i % 25 == 0:
            print(f"  {i}/{len(match_ids)} processed, {len(records)} usable so far")

        time.sleep(args.pause)

    df = pd.DataFrame(records)
    if df.empty:
        raise RuntimeError("No complete match details were returned; no feature file was written.")
    print(f"Patch counts:\n{df['patch'].value_counts(dropna=False).sort_index()}")
    out_path = out_dir / "match_features.csv"
    df.to_csv(out_path, index=False)
    print(f"Saved {len(df)} complete feature rows to {out_path}; skipped {skipped} unusable details.")


if __name__ == "__main__":
    main()
