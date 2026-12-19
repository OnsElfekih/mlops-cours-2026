"""Vérifie que le modèle ONNX prédit comme le modèle scikit-learn."""

import hashlib
import json
import os
import sys
from pathlib import Path

import mlflow
import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT))

from src.dataset_config import load_config  # noqa: E402

TOL = 1e-4

cfg = load_config(ROOT / "dataset.yaml")
MODEL_DIR = Path(
    os.getenv(
        "MODEL_OUTPUT_DIR",
        str(ROOT / "packaging" / "model"),
    )
)

if not MODEL_DIR.is_absolute():
    MODEL_DIR = ROOT / MODEL_DIR

MODEL_DIR = MODEL_DIR.resolve()

meta = json.loads((MODEL_DIR / "metadata.json").read_text())
actual_hash = hashlib.sha256((MODEL_DIR / "model.onnx").read_bytes()).hexdigest()
if actual_hash != meta["onnx_sha256"]:
    raise ValueError("Empreinte ONNX différente des métadonnées")

expected_alias = os.getenv("MODEL_ALIAS")
expected_version = os.getenv("MODEL_VERSION")

if expected_alias and meta["model_alias"] != expected_alias:
    raise ValueError("Alias incorrect")

if expected_version and str(meta["model_version"]) != expected_version:
    raise ValueError("Version incorrect")

X, _ = cfg.read_xy(ROOT / "data/processed/test.csv")

mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))

# Charger la version exacte du modèle exporté
skm = mlflow.sklearn.load_model(f"models:/{meta['model_name']}/{meta['model_version']}")

# Charger le modèle ONNX
sess = ort.InferenceSession(str(MODEL_DIR / "model.onnx"))

# Préparer les variables numériques et catégorielles
feed = {c: X[[c]].astype(np.float64).to_numpy() for c in cfg.numeric}

feed |= {c: X[[c]].fillna("").astype(str).to_numpy(dtype=object) for c in cfg.categorical}

# Comparer les probabilités
p1 = skm.predict_proba(X)[:, 1]
p2 = sess.run(["probabilities"], feed)[0][:, 1]

t = meta["threshold"]

max_diff = float(np.abs(p1 - p2).max())
same = float(((p1 >= t) == (p2 >= t)).mean())

print(
    f"{len(X)} rows · "
    f"max |p_sklearn - p_onnx| = {max_diff:.2e} · "
    f"same decision (threshold {t:.3f}) : {same:.1%}"
)

assert max_diff < TOL, "Divergence detected!"
assert same == 1.0, "Décisions différentes au seuil retenu"

print("OK: predictions match.")
