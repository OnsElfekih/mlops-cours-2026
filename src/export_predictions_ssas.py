# Fichier : src/export_predictions_ssas.py
"""Exporte les données German Credit + les prédictions du modèle champion pour SSAS.

Liaison MLOps -> BI : le modèle n'est PAS ré-entraîné. On recharge le modèle promu
(scoring-model@champion dans le Model Registry MLflow, la copie locale models/model, ou
l'export ONNX packaging/model/model.onnx du Lab 4 — utile si le cluster est indisponible),
on score chaque demande de crédit (train et test) et on écrit un CSV prêt à charger
dans SQL Server (base relationnelle, puis Data Warehouse et cube SSAS).

Colonnes produites :
  Credit_ID            identifiant stable (colonne id de params.yaml, ex. request_id)
  <attributs>          toutes les features de dataset.yaml (Age, Credit_Amount, Duration…)
  Actual_Risk          classe réelle      : 1 = classe positive de dataset.yaml (bad), 0 = good
  Predicted_Risk       classe prédite     : 1 si Risk_Probability >= Decision_Threshold
  Risk_Probability     probabilité de la classe positive (bad)
  Decision_Threshold   seuil du modèle (coût métier, choisi par src/train.py)
  Model_Version        version du Model Registry (« local » pour models/model)
  Dataset_Split        train / test (les métriques ML se calculent sur test uniquement)
  Scored_At            date et heure de l'export (UTC)

Usage ::

    python -m src.export_predictions_ssas                 # scoring-model@champion (MLflow)
    python -m src.export_predictions_ssas --local         # copie locale models/model
    python -m src.export_predictions_ssas --onnx          # packaging/model/model.onnx (sans MLflow)
    python -m src.export_predictions_ssas --out /chemin/predictions_ssas.csv
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import yaml
from mlflow import MlflowClient
from mlflow.models import Model
from sklearn.metrics import roc_auc_score

from src.dataset_config import load_config
from src.promote import MODEL_NAME
from src.train import MODEL_DIR, TEST_CSV, TRAIN_CSV

DEFAULT_URI = f"models:/{MODEL_NAME}@champion"
DEFAULT_OUT = Path("ssas/predictions_ssas.csv")
METRICS_JSON = Path("reports/metrics.json")
ONNX_DIR = Path("packaging/model")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model-uri", default=DEFAULT_URI, help=f"défaut : {DEFAULT_URI}")
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--local", action="store_true", help=f"utiliser la copie locale {MODEL_DIR}"
    )
    source.add_argument(
        "--onnx", action="store_true", help=f"utiliser l'export ONNX {ONNX_DIR}/model.onnx"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"défaut : {DEFAULT_OUT}")
    return parser.parse_args()


def sklearn_proba(model):
    """Probabilité de la classe 1 (= classe positive) pour un modèle scikit-learn."""
    classes = list(model.classes_)
    if sorted(classes) != [0, 1]:
        raise SystemExit(f"Classes inattendues dans le modèle : {classes}")
    positive_index = classes.index(1)
    return lambda X: model.predict_proba(X)[:, positive_index]


def onnx_proba(cfg):
    """Même entrée que l'API du Lab 4 (packaging/app/serve.py) : une entrée par colonne."""
    import onnxruntime as ort

    meta = json.loads((ONNX_DIR / "metadata.json").read_text(encoding="utf-8"))
    if meta.get("positive_class") != str(cfg.positive_class):
        raise SystemExit(f"Classe positive ONNX {meta.get('positive_class')} ≠ dataset.yaml")
    session = ort.InferenceSession(str(ONNX_DIR / "model.onnx"), providers=["CPUExecutionProvider"])

    def proba(X: pd.DataFrame):
        feed = {c: X[[c]].to_numpy(dtype=np.float64) for c in cfg.numeric}
        feed |= {c: X[[c]].fillna("").astype(str).to_numpy(dtype=object) for c in cfg.categorical}
        (probabilities,) = session.run(["probabilities"], feed)
        return probabilities[:, 1].astype(np.float64)  # colonne 1 = classe positive

    return proba, float(meta["threshold"]), str(meta["model_version"])


def load_model(args: argparse.Namespace, cfg):
    """Retourne (fonction X -> probabilité de la classe positive, seuil, version)."""
    if args.onnx:
        return onnx_proba(cfg)

    if args.local:
        meta = Model.load(str(MODEL_DIR)).metadata or {}
        model = mlflow.sklearn.load_model(str(MODEL_DIR))
        return sklearn_proba(model), float(meta["decision_threshold"]), "local"

    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    model = mlflow.sklearn.load_model(args.model_uri)
    meta = mlflow.models.get_model_info(args.model_uri).metadata or {}
    if "decision_threshold" not in meta:
        raise SystemExit(f"Seuil de décision absent des métadonnées de {args.model_uri}")

    version = "unknown"
    ref = args.model_uri.removeprefix("models:/")
    if "@" in ref:  # models:/nom@alias
        name, alias = ref.split("@", 1)
        version = MlflowClient().get_model_version_by_alias(name, alias).version
    elif "/" in ref:  # models:/nom/version
        version = ref.split("/", 1)[1]
    return sklearn_proba(model), float(meta["decision_threshold"]), str(version)


def pascal(column: str) -> str:
    """credit_amount -> Credit_Amount (noms de colonnes lisibles dans SQL Server)."""
    return "_".join(part.capitalize() for part in column.split("_"))


def main() -> None:
    args = parse_args()
    cfg = load_config()
    id_col = yaml.safe_load(Path("params.yaml").read_text(encoding="utf-8"))["prepare"]["id_column"]

    # Les mêmes fichiers que l'entraînement : identifiants et split train/test conservés
    frames = []
    for split, path in (("train", TRAIN_CSV), ("test", TEST_CSV)):
        if not path.exists():
            raise SystemExit(f"{path} introuvable : lancez `dvc pull` ou `python -m src.prepare`")
        part = pd.read_csv(path)
        part["Dataset_Split"] = split
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
    if df[id_col].duplicated().any():
        raise SystemExit(f"Identifiants {id_col} en double : export annulé")

    # Sens de 0 / 1 : la cible est encodée par cfg.encode_target (1 = classe positive)
    predict_proba, threshold, version = load_model(args, cfg)

    X = df[cfg.features].copy()
    X[cfg.numeric] = X[cfg.numeric].astype("float64")  # même typage que cfg.read_xy
    proba = predict_proba(X)

    out = pd.DataFrame({"Credit_ID": df[id_col].astype(int)})
    for column in cfg.features:
        out[pascal(column)] = df[column]
    out["Actual_Risk"] = cfg.encode_target(df[cfg.target]).to_numpy()
    out["Predicted_Risk"] = (proba >= threshold).astype(int)
    out["Risk_Probability"] = np.round(proba, 6)
    out["Decision_Threshold"] = round(threshold, 6)
    out["Model_Version"] = version
    out["Dataset_Split"] = df["Dataset_Split"]
    out["Scored_At"] = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
    out = out.sort_values("Credit_ID")

    # Contrôle : l'AUC sur test doit retrouver celle de l'évaluation MLOps
    test = out["Dataset_Split"] == "test"
    auc = roc_auc_score(out.loc[test, "Actual_Risk"], out.loc[test, "Risk_Probability"])
    if METRICS_JSON.exists():
        expected = json.loads(METRICS_JSON.read_text(encoding="utf-8")).get("roc_auc")
        if expected is not None and abs(auc - expected) > 0.005:
            print(
                f"ATTENTION : AUC test {auc:.4f} ≠ reports/metrics.json {expected} "
                "(metrics.json décrit peut-être un autre modèle que celui exporté)"
            )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.out, index=False, encoding="utf-8", lineterminator="\r\n")

    n_test = int(test.sum())
    print(f"Modèle {MODEL_NAME} version {version} · seuil {threshold:.4f}")
    print(f"{len(out)} lignes ({len(out) - n_test} train / {n_test} test) -> {args.out}")
    print(
        f"Taux réel 'bad' : {out['Actual_Risk'].mean():.1%} · "
        f"taux prédit : {out['Predicted_Risk'].mean():.1%} · AUC test : {auc:.4f}"
    )


if __name__ == "__main__":
    main()
