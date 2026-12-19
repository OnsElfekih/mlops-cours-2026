"""Analyse des essais HPO historiques sans relancer les expériences."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import optuna
import pandas as pd
from optuna.distributions import json_to_distribution
from optuna.importance import (
    FanovaImportanceEvaluator,
    get_param_importances,
)


def save_figure(path):
    plt.tight_layout()
    plt.savefig(path, dpi=160, bbox_inches="tight")
    plt.close()


def analyze_study(name, group, output):

    folder = output / name
    folder.mkdir(parents=True, exist_ok=True)

    completed = group[group["state"] == "COMPLETE"].sort_values("trial_number").copy()

    if len(completed) < 2:
        raise ValueError(f"Essais COMPLETE insuffisants : {name}")

    # Reconstruction en mémoire uniquement.
    study = optuna.create_study(direction="maximize")

    parameters = []

    for row in completed.itertuples(index=False):
        internal = json.loads(row.internal_params)
        distributions = {
            key: json_to_distribution(json.dumps(value))
            for key, value in json.loads(row.distributions).items()
        }

        params = {
            key: distributions[key].to_external_repr(value) for key, value in internal.items()
        }

        trial = optuna.trial.create_trial(
            params=params,
            distributions=distributions,
            value=float(row.objective_value),
            state=optuna.trial.TrialState.COMPLETE,
        )

        study.add_trial(trial)
        parameters.append(params)

    best = completed.loc[completed["objective_value"].idxmax()]

    # 1. Historique d'optimisation
    plt.figure(figsize=(10, 5))

    plt.scatter(
        completed["trial_number"],
        completed["objective_value"],
        label="Essais COMPLETE",
        color="#2563eb",
    )

    plt.step(
        completed["trial_number"],
        completed["objective_value"].cummax(),
        where="post",
        label="Meilleur score cumulé",
        color="#16a34a",
    )

    plt.xlabel("Numéro de l'essai")
    plt.ylabel("ROC-AUC CV")
    plt.title(f"Historique Optuna - {name}")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure(folder / "optimization_history.png")

    # 2. Importance des hyperparamètres
    importance = get_param_importances(
        study,
        evaluator=FanovaImportanceEvaluator(seed=42),
    )

    names = list(importance)
    values = list(importance.values())

    plt.figure(figsize=(8, 4))
    plt.barh(names, values, color="#2563eb")
    plt.xlim(0, 1)
    plt.xlabel("Importance relative")
    plt.title("Importance des hyperparamètres - fANOVA")

    for i, value in enumerate(values):
        plt.text(value, i, f" {value:.1%}", va="center")

    save_figure(folder / "parameter_importance.png")

    # 3. Espace de recherche
    plot_data = completed.copy()
    plot_data["C"] = [p["C"] for p in parameters]

    plot_data["class_weight"] = [str(p["class_weight"]) for p in parameters]

    plt.figure(figsize=(9, 5))

    for label, subset in plot_data.groupby("class_weight"):
        plt.scatter(
            subset["C"],
            subset["objective_value"],
            label=f"class_weight={label}",
        )

    plt.xscale("log")
    plt.xlabel("C")
    plt.ylabel("ROC-AUC CV")
    plt.title("Hyperparamètres et performance")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure(folder / "search_space.png")

    # 4. Répartition des états
    counts = group["state"].value_counts()

    colors = {
        "COMPLETE": "#16a34a",
        "PRUNED": "#eab308",
        "FAIL": "#dc2626",
    }

    plt.figure(figsize=(7, 4))

    plt.bar(
        counts.index,
        counts.values,
        color=[colors.get(state, "#64748b") for state in counts.index],
    )

    plt.ylabel("Nombre d'essais")
    plt.title("États des essais Optuna")

    for i, value in enumerate(counts.values):
        plt.text(i, value, str(value), ha="center", va="bottom")

    save_figure(folder / "trial_states.png")

    # 5. Rapport JSON
    summary = {
        "study_name": name,
        "total_trials": int(len(group)),
        "states": {str(k): int(v) for k, v in counts.items()},
        "best_trial": int(best["trial_number"]),
        "best_cv_roc_auc": float(best["objective_value"]),
        "best_params": study.best_params,
        "parameter_importance": {key: float(value) for key, value in importance.items()},
        "importance_completed_trials_only": True,
    }

    (folder / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))

    return summary


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        default="reports/hpo/trials_history.csv",
    )

    parser.add_argument(
        "--output",
        default="reports/hpo/analysis",
    )

    args = parser.parse_args()

    df = pd.read_csv(args.input)

    if df.duplicated(["study_name", "trial_number"]).any():
        raise ValueError("Essais dupliqués dans l'historique")

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    summaries = []

    for name, group in df.groupby("study_name"):
        summaries.append(analyze_study(name, group, output))

    (output / "comparison.json").write_text(
        json.dumps(summaries, indent=2),
        encoding="utf-8",
    )

    print("\nHPO_REPORT_GENERATED=OK")


if __name__ == "__main__":
    main()
