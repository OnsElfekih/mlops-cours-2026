# Fichier : monitoring/prediction-drift/pred_drift.py
"""Extension drift-predictions : calculs purs, sans cluster ni réseau.

Le Lab 7 surveille ce que le modèle REÇOIT (drift des features). Ce module surveille ce
qu'il RÉPOND et ce qu'il VAUT :

1. read_prediction_log : relit le journal JSON de l'API (une ligne par prédiction) et
   vérifie son schéma (identifiant, horodatage, score, décision, version du modèle).
2. score_window : drift de la distribution des scores (PSI) et du taux de refus sur une
   fenêtre, comparés à la référence ; utilisable sans aucun label.
3. join_ground_truth + performance : rapproche les labels arrivés en retard des
   prédictions par identifiant, puis calcule la métrique primaire et le coût métier.

Les seuils viennent de config.yaml, le coût (FN, FP) de dataset.yaml.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import roc_auc_score

HERE = Path(__file__).resolve().parent
LOG_COLUMNS = ["prediction_id", "ts", "model_version", "probability", "prediction"]
EPS = 1e-6  # évite log(0) quand une case de l'histogramme est vide


def load_settings(path: str | Path = HERE / "config.yaml") -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# --- 1. Journal des prédictions --------------------------------------------------------
def read_prediction_log(lines: Iterable[str], strict: bool = True) -> pd.DataFrame:
    """Lignes JSON du journal -> DataFrame (une ligne par prédiction).

    Les lignes qui ne sont pas des prédictions (autres journaux du conteneur) sont
    ignorées ; une prédiction sans un champ obligatoire est une erreur : sans identifiant,
    la vérité terrain ne peut plus être rapprochée. strict=False (job en production)
    écarte ces lignes au lieu d'échouer (API d'avant l'extension) ; df.attrs["invalid"]
    les compte.
    """
    invalid = 0
    records = []
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("event") != "prediction":
            continue
        missing = [c for c in LOG_COLUMNS if c not in rec]
        if missing:
            if strict:
                raise ValueError(f"prédiction journalisée sans {missing} : {line[:120]}")
            invalid += 1
            continue
        records.append({c: rec[c] for c in LOG_COLUMNS} | {"features": rec.get("features", {})})
    df = pd.DataFrame(records, columns=[*LOG_COLUMNS, "features"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df["probability"] = df["probability"].astype(float)
    df["prediction"] = df["prediction"].astype(int)
    df = df.drop_duplicates("prediction_id", keep="last").reset_index(drop=True)
    df.attrs["invalid"] = invalid
    return df


# --- 2. Drift des prédictions (sans labels) ---------------------------------------------
def psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index des scores, cases = quantiles de la référence."""
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf  # scores hors de l'étendue de référence
    ref = np.histogram(reference, edges)[0] / len(reference)
    cur = np.histogram(current, edges)[0] / len(current)
    ref, cur = np.clip(ref, EPS, None), np.clip(cur, EPS, None)
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def score_window(
    reference_scores: np.ndarray,
    window: pd.DataFrame,
    reference_rate: float,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Drift d'une fenêtre de prédictions : PSI des scores + écart du taux de refus."""
    s = settings["score_drift"]
    n = len(window)
    out: dict[str, Any] = {"rows": n, "reference_rate": reference_rate}
    if n < s["min_rows"]:
        return out | {"status": "insufficient", "alert": False}
    rate = float(window["prediction"].mean())
    value = psi(reference_scores, window["probability"].to_numpy(), s["psi_bins"])
    shift = abs(rate - reference_rate)
    alert = value > s["psi_threshold"] or shift > s["decision_rate_max_shift"]
    return out | {
        "status": "drift" if alert else "ok",
        "alert": alert,
        "psi": value,
        "decision_rate": rate,
        "decision_rate_shift": shift,
    }


# --- 3. Vérité terrain différée ---------------------------------------------------------
def join_ground_truth(predictions: pd.DataFrame, labels: pd.DataFrame) -> dict[str, Any]:
    """Rapproche les labels (prediction_id, label) des prédictions déjà journalisées.

    Un label dont l'identifiant est inconnu (prédiction hors fenêtre, journal perdu) est
    compté à part, jamais deviné ; une prédiction sans label attend encore le sien.
    """
    labels = labels.drop_duplicates("prediction_id", keep="last")
    joined = predictions.merge(labels[["prediction_id", "label"]], on="prediction_id")
    joined["label"] = joined["label"].astype(int)
    unknown = int((~labels["prediction_id"].isin(predictions["prediction_id"])).sum())
    coverage = len(joined) / len(predictions) if len(predictions) else 0.0
    return {"joined": joined, "unknown_labels": unknown, "coverage": coverage}


def business_cost(y_true: np.ndarray, y_pred: np.ndarray, cost_fn: float, cost_fp: float):
    """Coût total et moyen par décision (FN = défaut accordé, FP = bon client refusé)."""
    y_true, y_pred = np.asarray(y_true, dtype=int), np.asarray(y_pred, dtype=int)
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    total = fn * cost_fn + fp * cost_fp
    return {"fn": fn, "fp": fp, "cost": total, "cost_per_decision": total / max(len(y_true), 1)}


def performance(
    joined: pd.DataFrame, cost_fn: float, cost_fp: float, settings: dict[str, Any]
) -> dict[str, Any]:
    """ROC AUC et coût métier des prédictions dont le label est connu."""
    n = len(joined)
    if n < settings["ground_truth"]["min_labels"]:
        return {"labels": n, "status": "insufficient"}
    y = joined["label"].to_numpy()
    auc = float(roc_auc_score(y, joined["probability"])) if len(set(y)) == 2 else None
    cost = business_cost(y, joined["prediction"].to_numpy(), cost_fn, cost_fp)
    return {"labels": n, "status": "ok", "roc_auc": auc} | cost


def degraded(perf: dict[str, Any], baseline: dict[str, float], settings: dict[str, Any]) -> bool:
    """Alerte « dégradation de performance » : AUC en baisse ou coût en hausse."""
    if perf.get("status") != "ok":
        return False
    g = settings["ground_truth"]
    auc_drop = perf["roc_auc"] is not None and (
        baseline["roc_auc"] - perf["roc_auc"] > g["auc_drop_max"]
    )
    ref_cost = baseline["cost_per_decision"]
    cost_up = (
        ref_cost > 0 and (perf["cost_per_decision"] - ref_cost) / ref_cost > g["cost_increase_max"]
    )
    return bool(auc_drop or cost_up)
