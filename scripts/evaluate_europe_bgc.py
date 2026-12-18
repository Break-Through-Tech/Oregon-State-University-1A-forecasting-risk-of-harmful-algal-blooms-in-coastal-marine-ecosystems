"""Compare BGC and physical predictors on Europe-focused leave-future-out folds."""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
DATASET = DATA / "hab_model_dataset_bgc.csv"
FOLDS = DATA / "lfo_cross_validation_assignments.csv"
FOLD_RESULTS = DATA / "europe_bgc_lfo_results.csv"
SUMMARY = DATA / "europe_bgc_model_comparison.csv"

# The source region field is mostly missing, so use a transparent Europe /
# Northeast Atlantic bounding box for this exploratory regional evaluation.
EUROPE_BOUNDS = {"latitude": (34.0, 72.0), "longitude": (-25.0, 45.0)}

OCEAN_FEATURES = [
    "thetao_mean",
    "thetao_p95",
    "thetao_variance",
    "so_mean",
    "so_p95",
    "so_variance",
]
BGC_FEATURES = [
    f"{variable}{suffix}"
    for variable in ("no3", "po4", "si")
    for suffix in ("_mean7", "_mean30", "_chg14", "_chg30", "_chg60")
]
METRICS = (
    "accuracy",
    "balanced_accuracy",
    "precision",
    "recall",
    "f1",
    "average_precision",
    "roc_auc",
)


def build_model() -> Pipeline:
    return make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(max_iter=2000, random_state=42),
    )


def main() -> None:
    dataset = pd.read_csv(DATASET)
    assignments = pd.read_csv(FOLDS)

    required = {
        "record_id",
        "observation_date",
        "latitude",
        "longitude",
        "target",
        "matched_positive_record_id",
        *OCEAN_FEATURES,
        *BGC_FEATURES,
    }
    missing = sorted(required.difference(dataset.columns))
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")

    dates = pd.to_datetime(dataset["observation_date"], errors="raise")
    month = dates.dt.month
    dataset["sin_month"] = np.sin(2 * np.pi * month / 12)
    dataset["cos_month"] = np.cos(2 * np.pi * month / 12)

    lat_min, lat_max = EUROPE_BOUNDS["latitude"]
    lon_min, lon_max = EUROPE_BOUNDS["longitude"]
    europe = dataset.loc[
        dataset["latitude"].between(lat_min, lat_max)
        & dataset["longitude"].between(lon_min, lon_max)
    ].copy()
    if europe.empty:
        raise ValueError("The Europe coordinate bounds selected no dataset rows.")

    models = {
        "ocean_plus_season": OCEAN_FEATURES + ["sin_month", "cos_month"],
        "bgc_only": BGC_FEATURES,
        "ocean_season_plus_bgc": OCEAN_FEATURES
        + ["sin_month", "cos_month"]
        + BGC_FEATURES,
    }
    fold_results = []

    for fold in sorted(assignments["fold"].unique()):
        fold_assignments = assignments.loc[assignments["fold"].eq(fold)]
        train_ids = set(
            fold_assignments.loc[
                fold_assignments["split"].eq("train"), "record_id"
            ]
        )
        validation_ids = set(
            fold_assignments.loc[
                fold_assignments["split"].eq("validation"), "record_id"
            ]
        )
        train = europe.loc[europe["record_id"].isin(train_ids)]
        validation = europe.loc[europe["record_id"].isin(validation_ids)]

        if train.empty or validation.empty:
            raise ValueError(f"Fold {fold} has no Europe training or validation rows.")
        global_validation = dataset.loc[dataset["record_id"].isin(validation_ids)]
        validation_pair_ids = validation_ids | set(
            global_validation["matched_positive_record_id"].dropna()
        )
        crosses_validation_pair = (
            train["record_id"].isin(validation_pair_ids)
            | train["matched_positive_record_id"].isin(validation_pair_ids)
        )
        purged_pair_rows = int(crosses_validation_pair.sum())
        train = train.loc[~crosses_validation_pair]
        if train["target"].nunique() != 2 or validation["target"].nunique() != 2:
            raise ValueError(f"Fold {fold} must contain both classes in each split.")

        for model_name, features in models.items():
            if train[features].isna().all().any():
                raise ValueError(
                    f"Fold {fold} has a feature with no training values for "
                    f"{model_name}."
                )

            model = build_model()
            model.fit(train[features], train["target"])
            probabilities = model.predict_proba(validation[features])[:, 1]
            predictions = (probabilities >= 0.5).astype(int)
            actual = validation["target"]
            fold_results.append(
                {
                    "model": model_name,
                    "fold": fold,
                    "train_rows": len(train),
                    "validation_rows": len(validation),
                    "purged_pair_rows": purged_pair_rows,
                    "validation_start": validation["observation_date"].min(),
                    "validation_end": validation["observation_date"].max(),
                    "accuracy": accuracy_score(actual, predictions),
                    "balanced_accuracy": balanced_accuracy_score(
                        actual, predictions
                    ),
                    "precision": precision_score(
                        actual, predictions, zero_division=0
                    ),
                    "recall": recall_score(actual, predictions, zero_division=0),
                    "f1": f1_score(actual, predictions, zero_division=0),
                    "average_precision": average_precision_score(
                        actual, probabilities
                    ),
                    "roc_auc": roc_auc_score(actual, probabilities),
                }
            )

    results = pd.DataFrame(fold_results)
    results.to_csv(FOLD_RESULTS, index=False)
    summary = (
        results.groupby("model")[list(METRICS)]
        .agg(["mean", "std", "min", "max"])
        .round(4)
    )
    summary.columns = [f"{metric}_{stat}" for metric, stat in summary.columns]
    summary = summary.reset_index()
    summary.insert(1, "europe_rows", len(europe))
    summary.insert(2, "europe_events", int(europe["target"].sum()))
    summary.insert(3, "europe_pseudo_absences", int((europe["target"] == 0).sum()))
    summary.to_csv(SUMMARY, index=False)

    print(
        f"Europe bounds selected {len(europe)} rows "
        f"({int(europe['target'].sum())} HAB events, "
        f"{int((europe['target'] == 0).sum())} pseudo-absences)."
    )
    print(f"Per-fold metrics: {FOLD_RESULTS}")
    print(f"Model comparison: {SUMMARY}")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
