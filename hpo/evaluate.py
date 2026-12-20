"""Rapport Optuna sans entraînement par défaut. Évaluation sur demande explicite."""

import argparse
import json
import os
from collections import Counter

import mlflow
import mlflow.sklearn
import optuna
from mlflow.models import infer_signature

from hpo.config import file_sha256, load_hpo
from hpo.search import get_storage_url
from src.dataset_config import load_config
from src.train import (
    PIP_REQUIREMENTS,
    SKOPS_TRUSTED_TYPES,
    TEST_CSV,
    TRAIN_CSV,
    build_model,
    compute_metrics,
    decision_threshold,
)


def summarize(study):
    states = Counter(t.state.name for t in study.trials)
    complete = [t for t in study.trials if t.state == optuna.trial.TrialState.COMPLETE]
    result = {
        "study": study.study_name,
        "direction": study.direction.name,
        "total": len(study.trials),
        "states": dict(states),
        "protocol": study.user_attrs.get("hpo_protocol"),
        "best": None,
    }
    if complete:
        best = study.best_trial
        result["best"] = {
            "number": best.number,
            "value": best.value,
            "params": best.params,
            "mlflow_run_id": best.user_attrs.get("mlflow_run_id"),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-name", required=True, help="Nom exact d'une étude existante")
    parser.add_argument("--evaluate", action="store_true", help="Autorise un réentraînement")
    parser.add_argument("--baseline-run-id")
    parser.add_argument("--threshold-policy", choices=("baseline", "cost"))
    parser.add_argument(
        "--allow-legacy", action="store_true", help="Étude sans empreinte historique"
    )
    parser.add_argument("--train-csv", default=TRAIN_CSV)
    parser.add_argument("--test-csv", default=TEST_CSV)
    args = parser.parse_args()

    if args.evaluate and not (args.baseline_run_id and args.threshold_policy):
        parser.error("--evaluate exige --baseline-run-id et --threshold-policy")
    hpo = load_hpo()
    study = optuna.load_study(study_name=args.study_name, storage=get_storage_url(hpo))
    summary = summarize(study)
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    # La consultation des résultats ne crée ni run MLflow, ni essai, ni modèle.
    if not args.evaluate:
        return
    if summary["best"] is None:
        parser.error("Aucun essai COMPLETE")
    if any(summary["states"].get(state, 0) for state in ("RUNNING", "WAITING")):
        parser.error("Étude encore en cours")
    cfg = load_config()
    spec = summary["protocol"]
    if spec:
        if (
            spec["metric"] != cfg.primary_metric
            or spec["model"] != hpo["model"]
            or spec["model_seed"] != cfg.random_state
            or spec["train_sha256"] != file_sha256(args.train_csv)
        ):
            parser.error("Le dataset ou le protocole ne correspond pas à l'étude")
        if summary["total"] != spec["budget"]:
            parser.error("Étude incomplète")
    elif not args.allow_legacy:
        parser.error("Étude sans empreinte : --allow-legacy est requis pour une évaluation")
    direction = "MINIMIZE" if cfg.primary_metric == "business_cost" else "MAXIMIZE"
    if summary["direction"] != direction:
        parser.error("Direction Optuna incompatible avec la métrique")

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    baseline = mlflow.MlflowClient().get_run(args.baseline_run_id)
    if baseline.info.status != "FINISHED":
        parser.error("Run baseline non terminé")
    mlflow.set_experiment("scoring")
    best = study.best_trial
    X_train, y_train = cfg.read_xy(args.train_csv)
    X_test, y_test = cfg.read_xy(args.test_csv)
    baseline_threshold = float(baseline.data.params["decision_threshold"])
    cost_threshold = decision_threshold(cfg, best.params["class_weight"], y_train)
    threshold = baseline_threshold if args.threshold_policy == "baseline" else cost_threshold

    # Le seuil est fixé avant toute prédiction sur le test.
    model = build_model(cfg, hpo["model"], best.params, cfg.random_state)
    model.fit(X_train, y_train)
    metrics = compute_metrics(cfg, y_test, model.predict_proba(X_test)[:, 1], threshold)
    with mlflow.start_run(run_name=f"hpo-{best.number}-test-evaluation") as run:
        mlflow.set_tags(
            {
                "model_type": hpo["model"],
                "dataset": cfg.name,
                "optimization": "optuna",
                "launched_by": "hpo-evaluation",
                "hpo_study": study.study_name,
                "hpo_trial": str(best.number),
                "evaluation_dataset": "test.csv",
                "baseline_run_id": args.baseline_run_id,
                "hpo_trial_run_id": best.user_attrs.get("mlflow_run_id") or "unknown",
                "hpo_protocol_verified": str(spec is not None).lower(),
            }
        )
        mlflow.log_params(
            {
                **best.params,
                "model": hpo["model"],
                "random_state": cfg.random_state,
                "threshold_policy": args.threshold_policy,
                "decision_threshold": threshold,
                "decision_threshold_baseline": baseline_threshold,
                "decision_threshold_cost": cost_threshold,
                "train_sha256": file_sha256(args.train_csv),
                "test_sha256": file_sha256(args.test_csv),
            }
        )
        mlflow.log_metric(f"hpo_cv_{cfg.primary_metric}", best.value)
        mlflow.log_metrics(metrics)
        mlflow.sklearn.log_model(
            sk_model=model,
            name="model",
            signature=infer_signature(X_train, model.predict(X_train)),
            input_example=X_train.head(3),
            pip_requirements=PIP_REQUIREMENTS,
            skops_trusted_types=SKOPS_TRUSTED_TYPES,
            metadata={"decision_threshold": threshold},
        )
        print("Evaluation run:", run.info.run_id)
    print("Threshold:", threshold)
    for key, value in metrics.items():
        reference = baseline.data.metrics.get(key)
        print(key, "baseline:", reference, "HPO:", value)
    print("Aucune version ni alias du registre modifié.")


if __name__ == "__main__":
    main()
