"""Recherche d'hyperparamètres Optuna avec validation croisée."""

import argparse
import os
from pathlib import Path

import mlflow
import numpy as np
import optuna
from sklearn.model_selection import StratifiedKFold

from hpo.config import load_hpo, new_study_name, protocol, protocol_sha256
from src.dataset_config import load_config
from src.train import TRAIN_CSV, build_model, compute_metrics, decision_threshold


def objective(trial, cfg, X, y, folds, hpo=None):
    hpo = hpo if hpo is not None else load_hpo()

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

        model = build_model(cfg, hpo["model"], params, cfg.random_state)

        model.fit(X_train, y_train)

        threshold = decision_threshold(cfg, params["class_weight"], y_train)

        proba = model.predict_proba(X_valid)[:, 1]

        metrics = compute_metrics(cfg, y_valid, proba, threshold)

        scores.append(float(metrics[cfg.primary_metric]))
        costs.append(float(metrics["business_cost"]))
        trial.set_user_attr("cv_partial_business_cost", float(np.mean(costs)))
        trial.set_user_attr("folds_evaluated", step + 1)

        trial.report(float(np.mean(scores)), step)

        # Le dernier pli est déjà terminé : ne pas élaguer un essai complet.
        if step + 1 < folds and trial.should_prune():
            raise optuna.TrialPruned()

    trial.set_user_attr("cv_business_cost", float(np.mean(costs)))
    return float(np.mean(scores))


def tracked_objective(
    trial,
    cfg,
    X,
    y,
    folds,
    parent_run_id=None,
    worker_id=None,
    hpo=None,
    study_name=None,
):
    pruned = False
    score = None

    with mlflow.start_run(
        run_name=f"optuna-trial-{trial.number}",
        nested=True,
        tags=({"mlflow.parentRunId": parent_run_id} if parent_run_id else None),
    ):
        mlflow.set_tag("launched_by", "optuna")
        mlflow.set_tag("optuna_trial", str(trial.number))
        if study_name:
            mlflow.set_tag("hpo_study", study_name)
        trial.set_user_attr("mlflow_run_id", mlflow.active_run().info.run_id)

        if worker_id is not None:
            mlflow.set_tag("hpo_worker_id", str(worker_id))

        try:
            score = objective(trial, cfg, X, y, folds, hpo)

        except optuna.TrialPruned:
            pruned = True

        except Exception:
            mlflow.set_tag("optuna_state", "FAIL")
            raise

        # Enregistrer les paramètres dans le run enfant
        mlflow.log_params({key: str(value) for key, value in trial.params.items()})

        if "folds_evaluated" in trial.user_attrs:
            mlflow.log_metric("folds_evaluated", trial.user_attrs["folds_evaluated"])
        if pruned and "cv_partial_business_cost" in trial.user_attrs:
            mlflow.log_metric(
                "cv_partial_business_cost", trial.user_attrs["cv_partial_business_cost"]
            )
        elif "cv_business_cost" in trial.user_attrs:
            mlflow.log_metric("cv_business_cost", trial.user_attrs["cv_business_cost"])

        if pruned:
            mlflow.set_tag("optuna_state", "PRUNED")
        else:
            mlflow.log_metric(f"cv_{cfg.primary_metric}", score)
            mlflow.set_tag("optuna_state", "COMPLETE")

    # Lever l'exception après fermeture du run MLflow
    if pruned:
        raise optuna.TrialPruned()

    return score


def get_storage_url(hpo):
    """SQLite local ou PostgreSQL dans Kubernetes."""
    if os.getenv("HPO_STORAGE_URL"):
        return os.environ["HPO_STORAGE_URL"]

    if os.getenv("POSTGRES_HOST"):
        from sqlalchemy.engine import URL

        required = [
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
            "POSTGRES_DB",
        ]

        missing = [key for key in required if not os.getenv(key)]

        if missing:
            raise ValueError("Variables PostgreSQL absentes : " + ", ".join(missing))

        return URL.create(
            drivername="postgresql+psycopg",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ["POSTGRES_HOST"],
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.environ["POSTGRES_DB"],
        ).render_as_string(hide_password=False)

    return hpo["storage"]


def main():
    hpo = load_hpo()

    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=hpo["n_trials"])
    parser.add_argument("--folds", type=int, default=hpo["n_folds"])
    parser.add_argument(
        "--train-csv",
        type=Path,
        default=TRAIN_CSV,
        help="Chemin du dataset d'entraînement",
    )
    parser.add_argument("--study-name", help="Nom inédit. Par défaut, un nom unique est créé.")
    args = parser.parse_args()

    if args.trials < 1 or args.folds < 2:
        parser.error("trials >= 1 et folds >= 2 requis")

    cfg = load_config()
    X, y = cfg.read_xy(args.train_csv)

    Path("reports/hpo").mkdir(parents=True, exist_ok=True)

    direction = "minimize" if cfg.primary_metric == "business_cost" else "maximize"

    spec = protocol(hpo, cfg, args.train_csv, args.folds, args.trials)
    study = optuna.create_study(
        study_name=args.study_name or new_study_name(hpo["study_name"] + "-local"),
        storage=get_storage_url(hpo),
        load_if_exists=False,
        direction=direction,
        sampler=optuna.samplers.TPESampler(seed=hpo["seed"]),
        pruner=optuna.pruners.MedianPruner(
            n_startup_trials=hpo["pruner"]["n_startup_trials"],
            n_warmup_steps=hpo["pruner"]["n_warmup_steps"],
        ),
    )

    study.set_user_attr("hpo_protocol", spec)
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("scoring")

    with mlflow.start_run(run_name="optuna-hpo-study"):
        mlflow.set_tag("launched_by", "optuna")
        mlflow.log_param("hpo_study", study.study_name)
        mlflow.log_param("hpo_protocol_sha256", protocol_sha256(spec))
        mlflow.log_param("hpo_trials_requested", args.trials)
        mlflow.log_param("hpo_folds", args.folds)
        mlflow.log_param("hpo_seed", hpo["seed"])

        study.optimize(
            lambda trial: tracked_objective(
                trial, cfg, X, y, args.folds, hpo=hpo, study_name=study.study_name
            ),
            n_trials=args.trials,
        )

        if not any(t.state == optuna.trial.TrialState.COMPLETE for t in study.trials):
            raise RuntimeError("Aucun essai COMPLETE")
        mlflow.log_metric("hpo_best_cv_score", study.best_value)

        mlflow.log_params(
            {f"hpo_best_{key}": str(value) for key, value in study.best_params.items()}
        )

    print("\n===== RESULTATS OPTUNA =====")
    print("Étude :", study.study_name)
    print("Métrique :", cfg.primary_metric)
    print("Essais totaux :", len(study.trials))
    print("Meilleur score :", study.best_value)
    print("Hyperparamètres :", study.best_params)


if __name__ == "__main__":
    main()
