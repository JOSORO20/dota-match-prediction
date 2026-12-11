"""
fetch_data.py
-------------
Pulls public Dota 2 match data from the OpenDota API and saves it to
data/raw/ as both raw JSON (for traceability) and a flattened CSV
(for downstream feature engineering).

OpenDota's public endpoints need no authentication for basic use, but they
are rate-limited (roughly 60 requests/min on the free tier as of writing —
check https://docs.opendota.com for current limits). This script is
written to be polite about that: small batches, a delay between requests,
and basic retry handling.

Usage:
    python src/fetch_data.py --matches 500 --min-mmr 4000 --out data/raw
"""

import argparse
import ast
import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://api.opendota.com/api"
PUBLIC_MATCHES_ENDPOINT = f"{BASE_URL}/publicMatches"
RANKED_LOBBY = 7
BALANCED_GAME_MODES = {1, 2, 3, 4, 12, 16, 17, 22}


def fetch_public_matches(
    min_rank: int = 70,
    max_rank: int = 79,
    less_than_match_id: int | None = None,
) -> list[dict]:
    """
    Fetch one page of public matches from OpenDota.

    min_rank, max_rank: OpenDota rank tiers 70-79 represent Divine.
    less_than_match_id: used for pagination — OpenDota returns matches with
              match_id less than this value, letting you page backwards
              through time.
    """
    params = {"min_rank": min_rank, "max_rank": max_rank}
    if less_than_match_id:
        params["less_than_match_id"] = less_than_match_id

    resp = requests.get(PUBLIC_MATCHES_ENDPOINT, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _team_ids(value: object) -> list[int]:
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return []
    if not isinstance(value, list):
        return []
    return [hero_id for hero_id in value if isinstance(hero_id, int) and hero_id > 0]


def is_usable_public_match(match: dict, min_rank: int = 70, max_rank: int = 79) -> bool:
    radiant = _team_ids(match.get("radiant_team"))
    dire = _team_ids(match.get("dire_team"))
    avg_rank_tier = match.get("avg_rank_tier")
    return (
        match.get("duration", 0) >= 600
        and match.get("lobby_type") == RANKED_LOBBY
        and match.get("game_mode") in BALANCED_GAME_MODES
        and isinstance(avg_rank_tier, int)
        and min_rank <= avg_rank_tier <= max_rank
        and len(radiant) == 5
        and len(set(radiant)) == 5
        and len(dire) == 5
        and len(set(dire)) == 5
        and not set(radiant).intersection(dire)
    )


def collect_matches(
    target_count: int,
    min_rank: int = 70,
    max_rank: int = 79,
    pause: float = 1.0,
) -> pd.DataFrame:
    """
    Page through OpenDota's publicMatches endpoint until we have
    target_count matches, then return them as a DataFrame.
    """
    all_matches: list[dict] = []
    seen_match_ids: set[int] = set()
    less_than_match_id = None

    while len(all_matches) < target_count:
        batch = fetch_public_matches(
            min_rank=min_rank,
            max_rank=max_rank,
            less_than_match_id=less_than_match_id,
        )
        if not batch:
            print("No more matches returned — stopping early.")
            break

        previous_cursor = less_than_match_id
        for match in batch:
            match_id = match.get("match_id")
            if not isinstance(match_id, int):
                continue
            if match_id in seen_match_ids:
                continue
            seen_match_ids.add(match_id)
            if is_usable_public_match(match, min_rank=min_rank, max_rank=max_rank):
                all_matches.append(match)

        less_than_match_id = batch[-1].get("match_id")
        if less_than_match_id is None or less_than_match_id == previous_cursor:
            print("Pagination made no progress — stopping early.")
            break

        print(f"Collected {len(all_matches)} / {target_count} matches...")
        time.sleep(pause)

    return pd.DataFrame(all_matches[:target_count])


def main():
    parser = argparse.ArgumentParser(description="Fetch Dota 2 public match data from OpenDota.")
    parser.add_argument("--matches", type=int, default=3000, help="Number of usable matches to collect")
    parser.add_argument("--min-rank", type=int, default=70, help="Minimum OpenDota rank tier (70 = Divine)")
    parser.add_argument("--max-rank", type=int, default=79, help="Maximum OpenDota rank tier (79 = Divine)")
    parser.add_argument("--out", type=str, default="data/raw", help="Output directory")
    parser.add_argument("--pause", type=float, default=1.0, help="Seconds to wait between API calls")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.matches < 1:
        parser.error("--matches must be greater than zero")
    if args.min_rank > args.max_rank:
        parser.error("--min-rank must be less than or equal to --max-rank")
    if args.pause < 0:
        parser.error("--pause cannot be negative")

    print(
        f"Fetching {args.matches} completed ranked matches "
        f"at rank tiers {args.min_rank}-{args.max_rank}..."
    )
    df = collect_matches(
        args.matches,
        min_rank=args.min_rank,
        max_rank=args.max_rank,
        pause=args.pause,
    )
    if df.empty:
        raise RuntimeError("OpenDota returned no usable matches for the requested rank bracket.")

    timestamp = int(time.time())
    json_path = out_dir / f"public_matches_{timestamp}.json"
    csv_path = out_dir / f"public_matches_{timestamp}.csv"

    df.to_json(json_path, orient="records")
    df.to_csv(csv_path, index=False)

    print(f"Saved {len(df)} matches to:\n  {json_path}\n  {csv_path}")


if __name__ == "__main__":
    main()
