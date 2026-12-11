"""
Build a single-patch, draft-ready dataset from validated OpenDota match data.

Usage:
    python src/feature_engineering.py --input data/raw/details/match_features.csv --patch 61
"""

import argparse
import ast
from pathlib import Path

import pandas as pd


def parse_hero_list(cell: object) -> list[int]:
    """Parse hero lists saved as either Python lists or CSV string values."""
    if isinstance(cell, str):
        cell = ast.literal_eval(cell)
    if not isinstance(cell, list) or any(not isinstance(hero, int) or hero <= 0 for hero in cell):
        raise ValueError(f"Invalid hero list: {cell!r}")
    return cell


def one_hot_heroes(df: pd.DataFrame) -> pd.DataFrame:
    """Create side-specific one-hot features for the hero IDs in the dataset."""
    df = df.copy()
    df["radiant_heroes"] = df["radiant_heroes"].apply(parse_hero_list)
    df["dire_heroes"] = df["dire_heroes"].apply(parse_hero_list)

    all_hero_ids = sorted(
        {hero_id for row in df["radiant_heroes"] for hero_id in row}
        | {hero_id for row in df["dire_heroes"] for hero_id in row}
    )
    hero_cols = {}
    for hero_id in all_hero_ids:
        hero_cols[f"radiant_hero_{hero_id}"] = df["radiant_heroes"].apply(
            lambda heroes: int(hero_id in heroes)
        )
        hero_cols[f"dire_hero_{hero_id}"] = df["dire_heroes"].apply(
            lambda heroes: int(hero_id in heroes)
        )

    return pd.concat([df, pd.DataFrame(hero_cols, index=df.index)], axis=1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build single-patch model features.")
    parser.add_argument("--input", type=str, required=True, help="match_features.csv from fetch_match_details.py")
    parser.add_argument("--patch", type=int, required=True, help="Patch ID to include (check the input first)")
    parser.add_argument("--out", type=str, default="data/processed", help="Output directory")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(args.input)
    required = {"match_id", "patch", "radiant_win", "radiant_heroes", "dire_heroes"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Input dataset is missing required columns: {', '.join(sorted(missing))}")

    df["patch"] = pd.to_numeric(df["patch"], errors="coerce")
    df = df[df["patch"] == args.patch].copy()
    if df.empty:
        raise ValueError(f"No match rows found for patch {args.patch}.")

    df = df.dropna(subset=["radiant_win"])
    df["radiant_heroes"] = df["radiant_heroes"].apply(parse_hero_list)
    df["dire_heroes"] = df["dire_heroes"].apply(parse_hero_list)
    valid_drafts = df.apply(
        lambda row: len(row["radiant_heroes"]) == 5
        and len(set(row["radiant_heroes"])) == 5
        and len(row["dire_heroes"]) == 5
        and len(set(row["dire_heroes"])) == 5
        and not set(row["radiant_heroes"]).intersection(row["dire_heroes"]),
        axis=1,
    )
    rejected = int((~valid_drafts).sum())
    df = df[valid_drafts].copy()
    if df.empty:
        raise ValueError(f"No complete 5-versus-5 drafts found for patch {args.patch}.")

    df = one_hot_heroes(df)
    df["target"] = df["radiant_win"].astype(int)
    model_columns = [
        column
        for column in df.columns
        if column.startswith(("radiant_hero_", "dire_hero_"))
    ]
    for column in ("gold_diff_10min", "xp_diff_10min"):
        if column in df:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    model_df = df[["match_id", "patch", *model_columns]]
    for column in ("gold_diff_10min", "xp_diff_10min"):
        if column in df:
            model_df[column] = df[column]
    model_df["target"] = df["target"]

    out_path = out_dir / "model_dataset.csv"
    model_df.to_csv(out_path, index=False)
    print(
        f"Patch {args.patch}: saved {len(model_df)} complete drafts "
        f"({rejected} malformed drafts excluded) to {out_path}"
    )


if __name__ == "__main__":
    main()
