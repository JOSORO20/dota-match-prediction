"""
Compare and tune draft-only Dota 2 win-probability models.

Usage:
    python src/train_model.py --input data/processed/model_dataset.csv
"""

import argparse
import json
from itertools import product
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from xgboost import XGBClassifier


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-validate draft-only Dota win-prediction models.")
    parser.add_argument("--input", type=str, required=True, help="Single-patch model_dataset.csv")
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cv-folds", type=int, default=5)
    parser.add_argument("--metrics-out", type=str, default="reports/model_metrics.json")
    parser.add_argument("--importance-out", type=str, default="reports/feature_importance.csv")
    parser.add_argument("--model-out", type=str, default="models/draft_win_model.joblib")
    args = parser.parse_args()

    if not 0 < args.test_size < 1:
        parser.error("--test-size must be between zero and one")
    if args.cv_folds < 2:
        parser.error("--cv-folds must be at least two")

    df = pd.read_csv(args.input)
    if "target" not in df:
        raise ValueError("Input dataset must contain a 'target' column.")

    feature_columns = [
        column
        for column in df.columns
        if column.startswith(("radiant_hero_", "dire_hero_"))
    ]
    if not feature_columns:
        raise ValueError("Input dataset has no hero draft feature columns.")

    X = df[feature_columns].fillna(0)
    y = pd.to_numeric(df["target"], errors="raise").astype(int)
    if not set(y.unique()).issubset({0, 1}):
        raise ValueError("Target values must be binary (0 or 1).")
    if y.nunique() != 2:
        raise ValueError("Training data must include both Radiant and Dire wins.")
    if y.value_counts().min() < args.cv_folds:
        raise ValueError(
            f"Each target class needs at least {args.cv_folds} rows for stratified "
            f"{args.cv_folds}-fold cross-validation."
        )

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=args.test_size,
        random_state=args.seed,
        stratify=y,
    )
    if y_train.value_counts().min() < args.cv_folds:
        raise ValueError("The training split has too few examples in a class for the requested CV folds.")

    cv = StratifiedKFold(n_splits=args.cv_folds, shuffle=True, random_state=args.seed)
    results = []
    best_model = None
    best_roc_auc = float("-inf")

    for max_depth, n_estimators, learning_rate in product(
        (3, 5), (100, 200), (0.05, 0.1)
    ):
        model = XGBClassifier(
            max_depth=max_depth,
            n_estimators=n_estimators,
            learning_rate=learning_rate,
            eval_metric="logloss",
            random_state=args.seed,
            n_jobs=1,
        )
        accuracy_scores = cross_val_score(
            model, X_train, y_train, cv=cv, scoring="accuracy", n_jobs=-1
        )
        roc_auc_scores = cross_val_score(
            model, X_train, y_train, cv=cv, scoring="roc_auc", n_jobs=-1
        )
        candidate = {
            "max_depth": max_depth,
            "n_estimators": n_estimators,
            "learning_rate": learning_rate,
            "cv_accuracy_mean": float(accuracy_scores.mean()),
            "cv_accuracy_std": float(accuracy_scores.std()),
            "cv_roc_auc_mean": float(roc_auc_scores.mean()),
            "cv_roc_auc_std": float(roc_auc_scores.std()),
        }
        results.append(candidate)
        print(
            f"XGBoost {candidate['max_depth']=}, {candidate['n_estimators']=}, "
            f"{candidate['learning_rate']=}: "
            f"CV accuracy={candidate['cv_accuracy_mean']:.3f} "
            f"+/- {candidate['cv_accuracy_std']:.3f}, "
            f"ROC-AUC={candidate['cv_roc_auc_mean']:.3f} "
            f"+/- {candidate['cv_roc_auc_std']:.3f}"
        )
        if candidate["cv_roc_auc_mean"] > best_roc_auc:
            best_roc_auc = candidate["cv_roc_auc_mean"]
            best_model = model

    if best_model is None:
        raise RuntimeError("Hyperparameter search did not produce a model.")

    baseline = LogisticRegression(max_iter=2000)
    baseline_accuracy_scores = cross_val_score(
        baseline, X_train, y_train, cv=cv, scoring="accuracy", n_jobs=-1
    )
    baseline_roc_auc_scores = cross_val_score(
        baseline, X_train, y_train, cv=cv, scoring="roc_auc", n_jobs=-1
    )
    baseline.fit(X_train, y_train)
    baseline_probability = baseline.predict_proba(X_test)[:, 1]

    best_model.fit(X_train, y_train)
    predictions = best_model.predict(X_test)
    probabilities = best_model.predict_proba(X_test)[:, 1]
    holdout = {
        "accuracy": float(accuracy_score(y_test, predictions)),
        "roc_auc": float(roc_auc_score(y_test, probabilities)),
        "classification_report": classification_report(
            y_test, predictions, output_dict=True, zero_division=0
        ),
    }
    baseline_holdout = {
        "accuracy": float(accuracy_score(y_test, baseline.predict(X_test))),
        "roc_auc": float(roc_auc_score(y_test, baseline_probability)),
    }
    baseline_cv = {
        "accuracy_mean": float(baseline_accuracy_scores.mean()),
        "accuracy_std": float(baseline_accuracy_scores.std()),
        "roc_auc_mean": float(baseline_roc_auc_scores.mean()),
        "roc_auc_std": float(baseline_roc_auc_scores.std()),
    }

    print("\n=== Selected draft-only XGBoost ===")
    print(f"Holdout accuracy: {holdout['accuracy']:.3f}")
    print(f"Holdout ROC-AUC:  {holdout['roc_auc']:.3f}")
    print(classification_report(y_test, predictions, zero_division=0))
    print("\n=== Logistic regression baseline ===")
    print(f"Holdout accuracy: {baseline_holdout['accuracy']:.3f}")
    print(f"Holdout ROC-AUC:  {baseline_holdout['roc_auc']:.3f}")
    print(
        f"CV accuracy: {baseline_cv['accuracy_mean']:.3f} "
        f"+/- {baseline_cv['accuracy_std']:.3f}"
    )
    print(
        f"CV ROC-AUC:  {baseline_cv['roc_auc_mean']:.3f} "
        f"+/- {baseline_cv['roc_auc_std']:.3f}"
    )

    importances = pd.Series(best_model.feature_importances_, index=feature_columns)
    importance_df = importances.sort_values(ascending=False).rename("importance").reset_index()
    importance_df.columns = ["feature", "importance"]

    metrics_path = Path(args.metrics_out)
    importance_path = Path(args.importance_out)
    model_path = Path(args.model_out)
    for output_path in (metrics_path, importance_path, model_path):
        output_path.parent.mkdir(parents=True, exist_ok=True)

    metrics = {
        "rows": int(len(df)),
        "patch": int(df["patch"].iloc[0]) if "patch" in df and df["patch"].nunique() == 1 else None,
        "feature_count": len(feature_columns),
        "cv_folds": args.cv_folds,
        "seed": args.seed,
        "test_size": args.test_size,
        "selection_metric": "mean cross-validated ROC-AUC on training split",
        "xgboost_candidates": results,
        "selected_parameters": {
            key: best_model.get_params()[key]
            for key in ("max_depth", "n_estimators", "learning_rate")
        },
        "selected_cv": next(
            result
            for result in results
            if result["max_depth"] == best_model.max_depth
            and result["n_estimators"] == best_model.n_estimators
            and result["learning_rate"] == best_model.learning_rate
        ),
        "holdout": holdout,
        "logistic_regression_cv": baseline_cv,
        "logistic_regression_holdout": baseline_holdout,
    }
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    importance_df.to_csv(importance_path, index=False)

    final_model = XGBClassifier(**{
        **best_model.get_params(),
        "n_jobs": 1,
    })
    final_model.fit(X, y)
    hero_ids = sorted(
        {
            int(column.rsplit("_", 1)[1])
            for column in feature_columns
        }
    )
    joblib.dump(
        {
            "model": final_model,
            "feature_columns": feature_columns,
            "hero_ids": hero_ids,
            "patch": metrics["patch"],
        },
        model_path,
    )
    print(f"\nMetrics saved to {metrics_path}")
    print(f"Feature importances saved to {importance_path}")
    print(f"Draft model saved to {model_path}")


if __name__ == "__main__":
    main()
