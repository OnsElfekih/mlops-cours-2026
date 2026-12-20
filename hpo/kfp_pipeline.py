"""Pipeline Kubeflow HPO avec budget et parallélisme configurables."""

import os

from kfp import compiler, dsl, kubernetes
from kfp.dsl import Dataset, Input

from hpo.config import load_hpo
from pipelines.components import ingest_data, prepare_features, validate_data

HPO_IMAGE = os.getenv("HPO_IMAGE", "localhost:5001/scoring-hpo:1.0.6")

HPO = load_hpo()


@dsl.component(
    base_image=HPO_IMAGE,
    install_kfp_package=False,
)
def initialize_hpo_parent(
    train_data: Input[Dataset],
    budget: int,
    folds: int,
    parallelism: int,
) -> str:
    import os

    import mlflow
    import optuna

    from hpo.config import load_hpo, new_study_name, protocol, protocol_sha256
    from hpo.search import get_storage_url
    from src.dataset_config import load_config

    hpo = load_hpo()
    if (budget, folds, parallelism) != (hpo["n_trials"], hpo["n_folds"], hpo["parallelism"]):
        raise ValueError("Configuration compilée différente de l'image HPO")

    os.environ["POSTGRES_HOST"] = "optuna-postgres.hpo.svc.cluster.local"
    mlflow.set_tracking_uri("http://mlflow.mlflow:5000")
    storage = get_storage_url(hpo)
    if not storage.startswith("postgresql"):
        raise ValueError("Le pipeline KFP exige PostgreSQL")
    cfg = load_config()
    spec = protocol(hpo, cfg, train_data.path, folds, budget)

    mlflow.set_experiment("scoring")
    with mlflow.start_run(run_name="kfp-hpo-parallel-parent") as run:
        parent_id = run.info.run_id
        study = optuna.create_study(
            study_name=new_study_name(hpo["study_name"], parent_id),
            storage=storage,
            load_if_exists=False,
            direction=spec["direction"],
        )
        study.set_user_attr("hpo_protocol", spec)
        study.set_user_attr("parent_run_id", parent_id)
        mlflow.set_tags(
            {
                "launched_by": "kfp-hpo",
                "hpo_role": "parent",
                "hpo_phase": "initialized",
            }
        )
        mlflow.log_params(
            {
                "hpo_workers": parallelism,
                "hpo_study": study.study_name,
                "hpo_trials_requested": budget,
                "hpo_folds": folds,
                "hpo_protocol_sha256": protocol_sha256(spec),
            }
        )
    print("HPO_PARENT_CREATED=OK", study.study_name)
    return parent_id


@dsl.component(
    base_image=HPO_IMAGE,
    install_kfp_package=False,
)
def run_hpo_trial(
    train_data: Input[Dataset],
    parent_run_id: str,
    worker_id: int,
    folds: int,
    budget: int,
) -> int:

    import os
    import subprocess
    import sys

    os.environ["POSTGRES_HOST"] = "optuna-postgres.hpo.svc.cluster.local"

    os.environ["MLFLOW_TRACKING_URI"] = "http://mlflow.mlflow:5000"

    command = [
        sys.executable,
        "-m",
        "hpo.worker",
        "--train-csv",
        train_data.path,
        "--parent-run-id",
        parent_run_id,
        "--worker-id",
        str(worker_id),
        "--folds",
        str(folds),
        "--budget",
        str(budget),
    ]

    print("STARTING_WORKER=", worker_id)

    subprocess.run(
        command,
        check=True,
    )

    print("WORKER_COMPLETED=", worker_id)
    return worker_id


@dsl.component(base_image=HPO_IMAGE, install_kfp_package=False)
def summarize_hpo(parent_run_id: str, completed_workers: list[int], budget: int):
    import os
    from collections import Counter

    import mlflow
    import optuna

    from hpo.config import load_hpo
    from hpo.search import get_storage_url

    os.environ["POSTGRES_HOST"] = "optuna-postgres.hpo.svc.cluster.local"
    mlflow.set_tracking_uri("http://mlflow.mlflow:5000")
    client = mlflow.MlflowClient()
    parent = client.get_run(parent_run_id)
    study = optuna.load_study(
        study_name=parent.data.params["hpo_study"],
        storage=get_storage_url(load_hpo()),
    )
    counts = Counter(t.state.name for t in study.trials)
    if sorted(completed_workers) != list(range(budget)) or len(study.trials) != budget:
        raise ValueError("Nombre de workers ou d'essais différent du budget")
    worker_ids = [t.user_attrs.get("worker_id") for t in study.trials]
    if any(type(i) is not int for i in worker_ids) or sorted(worker_ids) != list(range(budget)):
        raise ValueError("Identifiants workers incohérents dans Optuna")
    if counts["COMPLETE"] + counts["PRUNED"] != budget or not counts["COMPLETE"]:
        raise ValueError("Étude incomplète ou sans essai COMPLETE")
    best = study.best_trial
    client.log_metric(parent_run_id, "hpo_best_cv_score", best.value)
    for state in ("COMPLETE", "PRUNED", "FAIL"):
        client.log_metric(parent_run_id, f"hpo_{state.lower()}", counts[state])
    client.log_param(parent_run_id, "hpo_best_trial", best.number)
    for key, value in best.params.items():
        client.log_param(parent_run_id, f"hpo_best_{key}", str(value))
    client.set_tag(parent_run_id, "hpo_phase", "complete")
    print("HPO_SUMMARY=OK", study.study_name, best.number, best.value)


@dsl.pipeline(
    name="hpo-parallel",
    description="Optuna parallel HPO with PostgreSQL and MLflow",
)
def hpo_pipeline():

    # 1. Ingestion
    ingest = ingest_data()
    ingest.set_caching_options(enable_caching=False)

    # 2. Validation
    validate = validate_data(
        raw_data=ingest.outputs["raw_data"],
    )

    # 3. Preparation
    prepare = prepare_features(
        raw_data=ingest.outputs["raw_data"],
    )

    prepare.after(validate)

    # 4. Initialisation unique
    parent = initialize_hpo_parent(
        train_data=prepare.outputs["train_data"],
        budget=HPO["n_trials"],
        folds=HPO["n_folds"],
        parallelism=HPO["parallelism"],
    )

    parent.after(prepare)

    parent.set_caching_options(enable_caching=False)

    kubernetes.use_secret_as_env(
        parent,
        secret_name="optuna-postgres-auth",
        secret_key_to_env={
            "POSTGRES_USER": "POSTGRES_USER",
            "POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
            "POSTGRES_DB": "POSTGRES_DB",
        },
    )

    # 5. Workers en parallèle selon params.yaml
    with dsl.ParallelFor(
        items=list(range(HPO["n_trials"])),
        parallelism=HPO["parallelism"],
    ) as worker_id:
        trial = run_hpo_trial(
            train_data=prepare.outputs["train_data"],
            parent_run_id=parent.output,
            worker_id=worker_id,
            folds=HPO["n_folds"],
            budget=HPO["n_trials"],
        )

        kubernetes.use_secret_as_env(
            trial,
            secret_name="optuna-postgres-auth",
            secret_key_to_env={
                "POSTGRES_USER": "POSTGRES_USER",
                "POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
                "POSTGRES_DB": "POSTGRES_DB",
            },
        )

        trial.set_cpu_request("500m")
        trial.set_cpu_limit("2")

        trial.set_memory_request("512Mi")
        trial.set_memory_limit("2Gi")

        trial.set_caching_options(enable_caching=False)

    summary = summarize_hpo(
        parent_run_id=parent.output,
        completed_workers=dsl.Collected(trial.output),
        budget=HPO["n_trials"],
    )
    summary.set_caching_options(enable_caching=False)
    kubernetes.use_secret_as_env(
        summary,
        secret_name="optuna-postgres-auth",
        secret_key_to_env={
            "POSTGRES_USER": "POSTGRES_USER",
            "POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
            "POSTGRES_DB": "POSTGRES_DB",
        },
    )


if __name__ == "__main__":
    compiler.Compiler().compile(
        pipeline_func=hpo_pipeline,
        package_path="hpo/kfp_pipeline.yaml",
    )

    print("HPO_PARALLEL_PIPELINE_COMPILED=OK")
