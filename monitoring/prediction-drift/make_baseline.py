# Fichier : monitoring/prediction-drift/make_baseline.py
"""Référence des prédictions : scores, taux de refus, ROC AUC et coût sur le jeu de test.

Le job compare chaque fenêtre de production à cette référence. Elle dépend du modèle :
à régénérer (et versionner) à chaque nouveau champion, le job prévient si la version du
modèle en production ne correspond plus.

  uv run python monitoring/prediction-drift/make_baseline.py
  # -> monitoring/prediction-drift/baseline.json
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.append(str(ROOT))
from src.dataset_config import load_config  # noqa: E402

spec = importlib.util.spec_from_file_location("pred_drift", HERE / "pred_drift.py")
pred_drift = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pred_drift)


def score(session: ort.InferenceSession, df: pd.DataFrame, cfg) -> np.ndarray:
    """Même entrée ONNX que l'API (packaging/app/serve.py) : une entrée par colonne."""
    feed = {c: df[[c]].to_numpy(dtype=np.float64) for c in cfg.numeric}
    feed |= {c: df[[c]].fillna("").astype(str).to_numpy(dtype=object) for c in cfg.categorical}
    (proba,) = session.run(["probabilities"], feed)
    return proba[:, 1]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model-dir", default=str(ROOT / "packaging" / "model"))
    p.add_argument("--data", default=str(ROOT / "data" / "processed" / "test.csv"))
    p.add_argument("--out", default=str(HERE / "baseline.json"))
    args = p.parse_args(argv)

    cfg = load_config(ROOT / "dataset.yaml")
    costs = yaml.safe_load((ROOT / "dataset.yaml").read_text())["metrics"]["cost_matrix"]
    meta = json.loads((Path(args.model_dir) / "metadata.json").read_text())
    threshold = float(meta["threshold"])
    df = pd.read_csv(args.data)
    y = (df[cfg.target].astype(str) == str(cfg.positive_class)).astype(int).to_numpy()

    session = ort.InferenceSession(str(Path(args.model_dir) / "model.onnx"))
    proba = score(session, df, cfg)
    decisions = (proba >= threshold).astype(int)
    labeled = pd.DataFrame({"label": y, "probability": proba, "prediction": decisions})
    settings = {"ground_truth": {"min_labels": 1}}
    perf = pred_drift.performance(
        labeled, costs["false_negative"], costs["false_positive"], settings
    )

    baseline = {
        "model_name": meta.get("model_name"),
        "model_version": str(meta.get("model_version")),
        "threshold": threshold,
        "source": Path(args.data).relative_to(ROOT).as_posix()
        if Path(args.data).is_relative_to(ROOT)
        else args.data,
        "rows": len(df),
        "decision_rate": float(decisions.mean()),
        "roc_auc": perf["roc_auc"],
        "cost_per_decision": perf["cost_per_decision"],
        "scores": [round(float(s), 6) for s in proba],
    }
    Path(args.out).write_text(json.dumps(baseline, indent=1) + "\n")
    print(
        f"Référence modèle v{baseline['model_version']} : {len(df)} lignes, "
        f"taux de refus {baseline['decision_rate']:.1%}, ROC AUC {baseline['roc_auc']:.3f}, "
        f"coût/décision {baseline['cost_per_decision']:.3f} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
