"""Recherche d'hyperparamètres Optuna avec validation croisée."""

import argparse
from pathlib import Path

import mlflow
import numpy as np
import optuna
import yaml
from sklearn.model_selection import StratifiedKFold

from src.dataset_config import load_config
from src.train import TRAIN_CSV, build_model, compute_metrics, decision_threshold


def objective(trial, cfg, X, y, folds):
    with open("params.yaml", encoding="utf-8") as f:
        hpo = yaml.safe_load(f)["hpo"]

    space = hpo["search_space"]

    params = {
        "C": trial.suggest_float(
            "C",
            space["C"]["low"],
            space["C"]["high"],
            log=space["C"]["log"],
        ),
        "class_weight": trial.suggest_categorical(
            "class_weight",
            space["class_weight"],
        ),
    }

    scores = []
    costs = []

    cv = StratifiedKFold(
        n_splits=folds,
        shuffle=True,
        random_state=cfg.random_state,
    )

    for step, (train_idx, valid_idx) in enumerate(cv.split(X, y)):
        X_train = X.iloc[train_idx]
        X_valid = X.iloc[valid_idx]
        y_train = y.iloc[train_idx]
        y_valid = y.iloc[valid_idx]

        model = build_model(
            cfg, "logistic_regression", params, cfg.random_state
        )

        model.fit(X_train, y_train)

        threshold = decision_threshold(
            cfg, params["class_weight"], y_train
        )

        proba = model.predict_proba(X_valid)[:, 1]

        metrics = compute_metrics(
            cfg, y_valid, proba, threshold
        )

        scores.append(float(metrics[cfg.primary_metric]))
        costs.append(float(metrics["business_cost"]))
        trial.set_user_attr("cv_business_cost", float(np.mean(costs)))

        trial.report(float(np.mean(scores)), step)

        if trial.should_prune():
            raise optuna.TrialPruned()

    return float(np.mean(scores))



def tracked_objective(trial, cfg, X, y, folds):
    pruned = False
    score = None

    with mlflow.start_run(
        run_name=f"optuna-trial-{trial.number}",
        nested=True,
    ):
        mlflow.set_tag("launched_by", "optuna")
        mlflow.set_tag("optuna_trial", str(trial.number))

        try:
            score = objective(trial, cfg, X, y, folds)

        except optuna.TrialPruned:
            pruned = True

        # Enregistrer les paramètres dans le run enfant
        mlflow.log_params({
            key: str(value)
            for key, value in trial.params.items()
        })

        if "cv_business_cost" in trial.user_attrs:
            mlflow.log_metric(
                "cv_business_cost",
                trial.user_attrs["cv_business_cost"],
            )

        if pruned:
            mlflow.set_tag("optuna_state", "PRUNED")
        else:
            mlflow.log_metric(
                f"cv_{cfg.primary_metric}", score
            )
            mlflow.set_tag("optuna_state", "COMPLETE")

    # Lever l'exception après fermeture du run MLflow
    if pruned:
        raise optuna.TrialPruned()

    return score


def main():
    with open("params.yaml", encoding="utf-8") as f:
        hpo = yaml.safe_load(f)["hpo"]

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--trials", type=int, default=hpo["n_trials"]
    )
    parser.add_argument(
        "--folds", type=int, default=hpo["n_folds"]
    )
    args = parser.parse_args()

    if args.trials < 1 or args.folds < 2:
        parser.error("trials >= 1 et folds >= 2 requis")

    cfg = load_config()
    X, y = cfg.read_xy(TRAIN_CSV)

    Path("reports/hpo").mkdir(
        parents=True, exist_ok=True
    )

    direction = (
        "minimize"
        if cfg.primary_metric == "business_cost"
        else "maximize"
    )

    study = optuna.create_study(
        study_name=hpo["study_name"],
        storage=hpo["storage"],
        load_if_exists=True,
        direction=direction,
        sampler=optuna.samplers.TPESampler(
            seed=hpo["seed"]
        ),
        pruner=optuna.pruners.MedianPruner(
            n_startup_trials=hpo["pruner"]["n_startup_trials"],
            n_warmup_steps=hpo["pruner"]["n_warmup_steps"],
        ),
    )

    mlflow.set_experiment("scoring")

    with mlflow.start_run(
        run_name="optuna-hpo-study"
    ):
        mlflow.set_tag("launched_by", "optuna")
        mlflow.log_param("hpo_trials_requested", args.trials)
        mlflow.log_param("hpo_folds", args.folds)
        mlflow.log_param("hpo_seed", hpo["seed"])

        study.optimize(
            lambda trial: tracked_objective(
                trial, cfg, X, y, args.folds
            ),
            n_trials=args.trials,
        )

        mlflow.log_metric(
            "hpo_best_cv_score", study.best_value
        )

        mlflow.log_params({
            f"hpo_best_{key}": str(value)
            for key, value in study.best_params.items()
        })

    print("\n===== RESULTATS OPTUNA =====")
    print("Métrique :", cfg.primary_metric)
    print("Essais totaux :", len(study.trials))
    print("Meilleur score :", study.best_value)
    print("Hyperparamètres :", study.best_params)


if __name__ == "__main__":
    main()
