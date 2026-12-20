"""Comparaison controlee Grid Search et Optuna."""

import argparse
import json
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
import optuna
import pandas as pd
import sklearn
from sklearn.model_selection import ParameterGrid
from threadpoolctl import threadpool_limits

from hpo.config import load_hpo, protocol
from hpo.search import objective
from src.dataset_config import load_config
from src.train import TRAIN_CSV


def build_grid(hpo):
    space = hpo["search_space"]
    weights = space["class_weight"]

    budget = hpo["n_trials"]

    if budget % len(weights) != 0:
        raise ValueError("Budget incompatible avec la grille")

    values = np.geomspace(
        space["C"]["low"],
        space["C"]["high"],
        budget // len(weights),
    )

    return {
        "C": values.tolist(),
        "class_weight": weights,
    }


def run_search(method, hpo, cfg, X, y, grid):
    if method == "grid_search":
        sampler = optuna.samplers.GridSampler(
            grid,
            seed=hpo["seed"],
        )
        pruner = optuna.pruners.NopPruner()

    elif method == "optuna":
        sampler = optuna.samplers.TPESampler(
            seed=hpo["seed"],
        )
        pruner = optuna.pruners.MedianPruner(
            n_startup_trials=hpo["pruner"]["n_startup_trials"],
            n_warmup_steps=hpo["pruner"]["n_warmup_steps"],
        )

    else:
        raise ValueError(method)

    study = optuna.create_study(
        direction="maximize",
        sampler=sampler,
        pruner=pruner,
    )

    start = time.perf_counter()

    study.optimize(
        lambda trial: objective(
            trial,
            cfg,
            X,
            y,
            hpo["n_folds"],
            hpo,
        ),
        n_trials=hpo["n_trials"],
        n_jobs=1,
        show_progress_bar=False,
    )

    elapsed = time.perf_counter() - start

    states = Counter(t.state.name for t in study.trials)

    if len(study.trials) != hpo["n_trials"]:
        raise RuntimeError("Budget non respecte")

    if states.get("FAIL", 0):
        raise RuntimeError("Essais en echec")

    folds_evaluated = sum(t.user_attrs.get("folds_evaluated", 0) for t in study.trials)

    summary = {
        "method": method,
        "total_trials": len(study.trials),
        "completed": states.get("COMPLETE", 0),
        "pruned": states.get("PRUNED", 0),
        "failed": states.get("FAIL", 0),
        "folds_evaluated": folds_evaluated,
        "elapsed_seconds": elapsed,
        "best_trial": study.best_trial.number,
        "best_cv_roc_auc": study.best_value,
        "best_params": study.best_params,
        "best_cv_business_cost": (study.best_trial.user_attrs["cv_business_cost"]),
    }

    rows = []

    for trial in study.trials:
        rows.append(
            {
                "method": method,
                "trial": trial.number,
                "state": trial.state.name,
                "C": trial.params.get("C"),
                "class_weight": trial.params.get("class_weight"),
                "cv_roc_auc": (trial.value if trial.state.name == "COMPLETE" else None),
                "cv_business_cost": trial.user_attrs.get("cv_business_cost"),
                "folds_evaluated": trial.user_attrs.get("folds_evaluated", 0),
                "duration_seconds": (
                    trial.duration.total_seconds() if trial.duration is not None else None
                ),
            }
        )

    return summary, rows


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--train-csv",
        type=Path,
        default=TRAIN_CSV,
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="Autorise l'execution du benchmark",
    )

    args = parser.parse_args()

    hpo = load_hpo()
    cfg = load_config()

    if cfg.primary_metric != "roc_auc":
        raise ValueError("Le benchmark exige la ROC-AUC")

    grid = build_grid(hpo)

    assert len(list(ParameterGrid(grid))) == hpo["n_trials"]

    spec = protocol(
        hpo,
        cfg,
        args.train_csv,
        hpo["n_folds"],
        hpo["n_trials"],
    )

    print("===== PROTOCOLE =====")
    print(json.dumps(spec, indent=2))
    print("Configurations Grid:", len(list(ParameterGrid(grid))))
    print("Budget Optuna:", hpo["n_trials"])

    if not args.execute:
        print("BENCHMARK_PLAN_VALIDATED=OK")
        print("Aucun entrainement lance.")
        return

    X, y = cfg.read_xy(args.train_csv)

    output = Path("reports/hpo/benchmark") / f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    output.mkdir(parents=True, exist_ok=False)

    results = []
    trials = []

    optuna.logging.set_verbosity(optuna.logging.WARNING)

    with threadpool_limits(limits=1):
        for method in ("grid_search", "optuna"):
            print("\n===== " + method.upper() + " =====")

            summary, rows = run_search(method, hpo, cfg, X, y, grid)

            results.append(summary)
            trials.extend(rows)

            print(json.dumps(summary, indent=2))

    report = {
        "protocol": spec,
        "execution": "sequential_single_thread",
        "optuna_version": optuna.__version__,
        "sklearn_version": sklearn.__version__,
        "results": results,
    }

    pd.DataFrame(trials).to_csv(
        output / "trials.csv",
        index=False,
    )

    pd.DataFrame(results).to_csv(
        output / "comparison.csv",
        index=False,
    )

    (output / "summary.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\nResults:", output)
    print("BENCHMARK_COMPLETED=OK")


if __name__ == "__main__":
    main()
