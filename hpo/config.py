"""Configuration et identité des études HPO, sans accès à la base."""

import hashlib
import json
from pathlib import Path
from uuid import uuid4

import yaml


def load_hpo(path="params.yaml"):
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["hpo"]
    for key, minimum in (("n_trials", 1), ("n_folds", 2), ("parallelism", 1), ("seed", 0)):
        value = config[key]
        if type(value) is not int or value < minimum:
            raise ValueError(f"hpo.{key} doit être un entier >= {minimum}")
    if config["model"] != "logistic_regression":
        raise ValueError("Seule logistic_regression est prise en charge")
    if not isinstance(config["study_name"], str) or not config["study_name"].strip():
        raise ValueError("hpo.study_name doit être renseigné")
    space = config["search_space"]
    if not 0 < space["C"]["low"] < space["C"]["high"]:
        raise ValueError("Bornes de C invalides")
    weights = space["class_weight"]
    if not weights or any(w not in (None, "balanced") for w in weights):
        raise ValueError("class_weight doit contenir null ou balanced")
    return config


def new_study_name(prefix, identity=None):
    """Une exécution = une étude. Le nom est conservé dans MLflow et Optuna."""
    return f"{prefix}-{identity or uuid4().hex}"


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def protocol(hpo, cfg, train_csv, folds, budget):
    """Figé avant tout essai, vérifié par chaque worker."""
    if folds < 2 or budget < 1:
        raise ValueError("folds >= 2 et budget >= 1 requis")
    return {
        "model": hpo["model"],
        "metric": cfg.primary_metric,
        "direction": "minimize" if cfg.primary_metric == "business_cost" else "maximize",
        "folds": folds,
        "budget": budget,
        "sampler_seed": hpo["seed"],
        "model_seed": cfg.random_state,
        "search_space": hpo["search_space"],
        "pruner": hpo["pruner"],
        "train_sha256": file_sha256(train_csv),
    }


def protocol_sha256(spec):
    return hashlib.sha256(
        json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def require_protocol(stored, expected):
    if stored != expected:
        raise ValueError("Protocole de l'étude différent ou absent. Aucun essai lancé.")
