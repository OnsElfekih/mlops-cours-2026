"""Un essai par worker, dans l'étude créée par le parent KFP."""

import argparse
import os

import mlflow
import optuna

from hpo.config import load_hpo, protocol, require_protocol
from hpo.search import get_storage_url, tracked_objective
from src.dataset_config import load_config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-csv", required=True)
    parser.add_argument("--parent-run-id", required=True)
    parser.add_argument("--worker-id", type=int, required=True)
    parser.add_argument("--folds", type=int, required=True)
    parser.add_argument("--budget", type=int, required=True)
    args = parser.parse_args()

    hpo = load_hpo()
    cfg = load_config()
    if not 0 <= args.worker_id < args.budget:
        parser.error("worker-id hors budget")
    if args.budget != hpo["n_trials"] or args.folds != hpo["n_folds"]:
        parser.error("La configuration compilée ne correspond pas à l'image HPO")
    storage = get_storage_url(hpo)
    if not storage.startswith("postgresql"):
        raise ValueError("Les workers KFP exigent PostgreSQL")

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("scoring")
    parent = mlflow.MlflowClient().get_run(args.parent_run_id)
    study = optuna.load_study(
        study_name=parent.data.params["hpo_study"],
        storage=storage,
        sampler=optuna.samplers.TPESampler(seed=hpo["seed"] + args.worker_id),
        pruner=optuna.pruners.MedianPruner(**hpo["pruner"]),
    )
    spec = protocol(hpo, cfg, args.train_csv, args.folds, args.budget)
    require_protocol(study.user_attrs.get("hpo_protocol"), spec)
    if study.user_attrs.get("parent_run_id") != args.parent_run_id:
        raise ValueError("Le run MLflow ne correspond pas à cette étude")

    previous = study.get_trials(deepcopy=False)
    if any(t.user_attrs.get("worker_id") == args.worker_id for t in previous):
        raise RuntimeError("Worker déjà exécuté : aucun nouvel essai lancé")
    if len(previous) >= args.budget:
        raise RuntimeError("Budget atteint : aucun nouvel essai lancé")

    X, y = cfg.read_xy(args.train_csv)

    def run_trial(trial):
        trial.set_user_attr("worker_id", args.worker_id)
        return tracked_objective(
            trial,
            cfg,
            X,
            y,
            args.folds,
            parent_run_id=args.parent_run_id,
            worker_id=args.worker_id,
            hpo=hpo,
            study_name=study.study_name,
        )

    study.optimize(run_trial, n_trials=1)
    print("HPO_WORKER=OK", args.worker_id, study.study_name)


if __name__ == "__main__":
    main()
