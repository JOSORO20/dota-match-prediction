"""Predict a Dota 2 draft's win probability from hero IDs.

Example:
    python src/predict_draft.py --radiant 1,2,3,4,5 --dire 6,7,8,9,10
"""

import argparse
from pathlib import Path

import joblib
import pandas as pd


def parse_heroes(value: str, side: str) -> list[int]:
    try:
        heroes = [int(hero.strip()) for hero in value.split(",")]
    except ValueError as exc:
        raise ValueError(f"{side} heroes must be comma-separated numeric hero IDs.") from exc
    if len(heroes) != 5 or len(set(heroes)) != 5 or any(hero <= 0 for hero in heroes):
        raise ValueError(f"Provide exactly five distinct positive hero IDs for {side}.")
    return heroes


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate win probability from a Dota 2 draft.")
    parser.add_argument("--radiant", required=True, help="Five comma-separated Radiant hero IDs")
    parser.add_argument("--dire", required=True, help="Five comma-separated Dire hero IDs")
    parser.add_argument("--model", default="models/draft_win_model.joblib", help="Trained model artifact")
    args = parser.parse_args()

    radiant = parse_heroes(args.radiant, "Radiant")
    dire = parse_heroes(args.dire, "Dire")
    if set(radiant).intersection(dire):
        parser.error("A hero cannot appear on both teams.")

    model_path = Path(args.model)
    if not model_path.is_file():
        parser.error(f"Model artifact not found: {model_path}. Run src/train_model.py first.")
    artifact = joblib.load(model_path)
    model = artifact["model"]
    feature_columns = artifact["feature_columns"]
    known_heroes = set(artifact["hero_ids"])
    unknown_heroes = (set(radiant) | set(dire)).difference(known_heroes)
    if unknown_heroes:
        parser.error(
            "These hero IDs were not present in the training data: "
            + ", ".join(map(str, sorted(unknown_heroes)))
        )

    row = {column: 0 for column in feature_columns}
    for hero_id in radiant:
        row[f"radiant_hero_{hero_id}"] = 1
    for hero_id in dire:
        row[f"dire_hero_{hero_id}"] = 1
    probability = model.predict_proba(pd.DataFrame([row], columns=feature_columns))[0, 1]

    print(f"Radiant win probability: {probability:.1%}")
    print(f"Dire win probability:    {1 - probability:.1%}")
    print("Draft-only estimate; it does not account for in-game events or player skill.")


if __name__ == "__main__":
    main()
