"""Comparaison des résultats MLflow historiques sans entraînement."""

import argparse
import json
from pathlib import Path

import pandas as pd
from mlflow import MlflowClient


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--candidate-run-id", required=True)
    parser.add_argument("--baseline-run-id", required=True)
    parser.add_argument(
        "--output",
        default="reports/hpo/comparison",
    )

    args = parser.parse_args()

    client = MlflowClient()

    exp = client.get_experiment_by_name("scoring")

    assert exp is not None

    runs = client.search_runs(
        experiment_ids=[exp.experiment_id],
        filter_string="tags.launched_by = 'grid_search'",
        max_results=1000,
    )

    rows = []

    for run in runs:

        if run.info.status != "FINISHED":
            continue

        rows.append({
            "run_id": run.info.run_id,
            "model": run.data.params.get("model"),
            "C": run.data.params.get("C"),
            "class_weight": run.data.params.get("class_weight"),
            "decision_threshold": run.data.params.get(
                "decision_threshold"
            ),
            "roc_auc": run.data.metrics.get("roc_auc"),
            "business_cost": run.data.metrics.get("business_cost"),
        })

    df = pd.DataFrame(rows)

    logistic = df[
        df["model"] == "logistic_regression"
    ].dropna(subset=["roc_auc"])

    assert not logistic.empty

    best_grid = logistic.loc[
        logistic["roc_auc"].idxmax()
    ]

    candidate = client.get_run(args.candidate_run_id)
    baseline = client.get_run(args.baseline_run_id)

    assert candidate.info.status == "FINISHED"
    assert baseline.info.status == "FINISHED"

    metrics = [
        "roc_auc",
        "average_precision",
        "f1",
        "precision",
        "recall",
        "accuracy",
        "business_cost",
    ]

    comparison = []

    for metric in metrics:

        base = baseline.data.metrics[metric]

        tuned = candidate.data.metrics[
            f"test_fixed_{metric}"
        ]

        comparison.append({
            "metric": metric,
            "baseline": base,
            "optuna": tuned,
            "delta": tuned - base,
        })

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        output / "grid_search_runs.csv",
        index=False,
    )

    metrics_df = pd.DataFrame(comparison)

    metrics_df.to_csv(
        output / "baseline_vs_optuna.csv",
        index=False,
    )

    summary = {
        "grid_search_finished_runs": len(df),
        "grid_search_logistic_runs": len(logistic),
        "best_grid_by_roc_auc": {
            "run_id": best_grid["run_id"],
            "roc_auc": float(best_grid["roc_auc"]),
            "business_cost": float(best_grid["business_cost"]),
        },
        "baseline_run_id": baseline.info.run_id,
        "candidate_run_id": candidate.info.run_id,
        "comparison_protocol": (
            "Historical exploratory comparison on test metrics"
        ),
        "controlled_cv_comparison": False,
    }

    (output / "comparison.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))

    print("\n===== BASELINE VS OPTUNA =====")
    print(metrics_df.to_string(index=False))

    print("\nGRID_OPTUNA_COMPARISON=OK")


if __name__ == "__main__":
    main()
