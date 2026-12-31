# Fichier : tests/test_prediction_drift.py
"""Tests de l'extension drift-predictions (aucun cluster nécessaire)."""

import importlib.util
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from pipelines.gitops import payload
from src.dataset_config import load_config

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "pred_drift", ROOT / "monitoring" / "prediction-drift" / "pred_drift.py"
)
pd_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd_mod)

settings = pd_mod.load_settings()
cfg = load_config(ROOT / "dataset.yaml")
rng = np.random.default_rng(0)


def log_line(i: int, p: float, **extra) -> str:
    rec = {
        "event": "prediction",
        "prediction_id": f"id{i}",
        "ts": "2026-12-20T12:00:00.000+00:00",
        "model_version": "v1",
        "api_version": "2.1",
        "probability": p,
        "prediction": int(p >= 0.5),
        "features": {cfg.numeric[0]: 30} if cfg.numeric else {},
    } | extra
    return json.dumps(rec)


def window(scores: np.ndarray, threshold: float = 0.5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "prediction_id": [f"id{i}" for i in range(len(scores))],
            "probability": scores,
            "prediction": (scores >= threshold).astype(int),
        }
    )


# --- Configuration ----------------------------------------------------------------------
def test_seuils_dans_la_config_et_cout_dans_dataset_yaml():
    assert {"score_drift", "ground_truth"} <= settings.keys()
    costs = yaml.safe_load((ROOT / "dataset.yaml").read_text())["metrics"]["cost_matrix"]
    assert costs["false_negative"] > costs["false_positive"] > 0


# --- 1. Journalisation ------------------------------------------------------------------
def test_journal_relu_avec_schema():
    lines = ["démarrage du serveur", log_line(1, 0.2), log_line(2, 0.8), '{"event":"other"}']
    df = pd_mod.read_prediction_log(lines)
    assert list(df["prediction_id"]) == ["id1", "id2"]
    assert set(df["model_version"]) == {"v1"}
    assert str(df["ts"].dt.tz) == "UTC"
    assert list(df["prediction"]) == [0, 1]


def test_journal_sans_identifiant_refuse():
    rec = json.loads(log_line(1, 0.3))
    del rec["prediction_id"]
    with pytest.raises(ValueError, match="prediction_id"):
        pd_mod.read_prediction_log([json.dumps(rec)])


def test_journal_doublon_garde_le_dernier():
    df = pd_mod.read_prediction_log([log_line(1, 0.2), log_line(1, 0.9)])
    assert len(df) == 1 and df["probability"].iloc[0] == 0.9


def test_api_renvoie_et_journalise_l_identifiant(api, caplog):
    serve = sys.modules["app.serve"]
    if not serve.LOG_PREDICTIONS:
        pytest.skip("LOG_PREDICTIONS=false")
    serve.prediction_log.propagate = True  # le journal va sur stdout ; caplog l'intercepte
    try:
        with caplog.at_level(logging.INFO, logger="scoring.predictions"):
            r = api.post("/predict", json=payload(n=3))
    finally:
        serve.prediction_log.propagate = False
    assert r.status_code == 200
    ids = [p["prediction_id"] for p in r.json()["predictions"]]
    assert len(set(ids)) == 3
    logged = pd_mod.read_prediction_log(rec.getMessage() for rec in caplog.records)
    assert set(ids) <= set(logged["prediction_id"])
    assert set(logged["model_version"]) == {serve.MODEL_VERSION}


# --- 2. Drift des prédictions -----------------------------------------------------------
REFERENCE = rng.beta(2, 5, 5000)
REF_RATE = float((REFERENCE >= 0.5).mean())


def test_psi_nul_sur_la_meme_distribution():
    assert pd_mod.psi(REFERENCE, rng.beta(2, 5, 2000)) < 0.1


def test_lot_non_derive_pas_d_alerte():
    res = pd_mod.score_window(REFERENCE, window(rng.beta(2, 5, 1000)), REF_RATE, settings)
    assert res["status"] == "ok" and not res["alert"]


def test_lot_derive_alerte():
    res = pd_mod.score_window(REFERENCE, window(rng.beta(5, 2, 1000)), REF_RATE, settings)
    assert res["alert"] and res["psi"] > settings["score_drift"]["psi_threshold"]
    assert res["decision_rate_shift"] > settings["score_drift"]["decision_rate_max_shift"]


def test_fenetre_trop_petite_pas_de_verdict():
    res = pd_mod.score_window(REFERENCE, window(rng.beta(5, 2, 10)), REF_RATE, settings)
    assert res["status"] == "insufficient" and not res["alert"]


# --- 3. Vérité terrain différée et coût métier ------------------------------------------
def test_jointure_labels_en_retard_et_identifiants_inconnus():
    preds = window(np.array([0.1, 0.7, 0.4, 0.9]))
    labels = pd.DataFrame({"prediction_id": ["id0", "id1", "inconnu"], "label": [0, 1, 1]})
    res = pd_mod.join_ground_truth(preds, labels)
    assert list(res["joined"]["prediction_id"]) == ["id0", "id1"]  # id2, id3 : en attente
    assert res["unknown_labels"] == 1
    assert res["coverage"] == 0.5


def test_cout_metier_fn_plus_cher_que_fp():
    # 1 FN (défaut accordé) et 2 FP (bons clients refusés), FN = 5, FP = 1
    cost = pd_mod.business_cost([1, 0, 0, 1], [0, 1, 1, 1], cost_fn=5, cost_fp=1)
    assert (cost["fn"], cost["fp"], cost["cost"]) == (1, 2, 7)
    assert cost["cost_per_decision"] == 7 / 4


def test_degradation_de_performance_detectee():
    n = settings["ground_truth"]["min_labels"]
    y = rng.integers(0, 2, n)
    good = pd.DataFrame({"label": y, "probability": np.clip(y * 0.6 + rng.random(n) * 0.4, 0, 1)})
    good["prediction"] = (good["probability"] >= 0.5).astype(int)
    perf = pd_mod.performance(good, 5, 1, settings)
    baseline = {"roc_auc": perf["roc_auc"], "cost_per_decision": perf["cost_per_decision"]}
    assert not pd_mod.degraded(perf, baseline, settings)

    bad = good.assign(probability=rng.random(n))  # scores devenus aléatoires
    bad["prediction"] = (bad["probability"] >= 0.5).astype(int)
    assert pd_mod.degraded(pd_mod.performance(bad, 5, 1, settings), baseline, settings)


def test_trop_peu_de_labels_pas_de_verdict():
    few = pd.DataFrame({"label": [0, 1], "probability": [0.2, 0.8], "prediction": [0, 1]})
    perf = pd_mod.performance(few, 5, 1, settings)
    assert perf["status"] == "insufficient"
    assert not pd_mod.degraded(perf, {"roc_auc": 0.8, "cost_per_decision": 0.5}, settings)


# --- Job de bout en bout (fichiers locaux, horloge simulée) -----------------------------
job_spec = importlib.util.spec_from_file_location(
    "pred_drift_job", ROOT / "monitoring" / "prediction-drift" / "job.py"
)
job = importlib.util.module_from_spec(job_spec)
job_spec.loader.exec_module(job)


def write_log(path: Path, scores: np.ndarray, ts: datetime, threshold: float) -> list[str]:
    ids = [f"p{ts.timestamp():.0f}-{i}" for i in range(len(scores))]
    lines = [
        json.dumps(
            {
                "event": "prediction",
                "prediction_id": pid,
                "ts": ts.isoformat(),
                "model_version": "test",
                "probability": float(p),
                "prediction": int(p >= threshold),
                "features": {},
            }
        )
        for pid, p in zip(ids, scores, strict=True)
    ]
    path.write_text("\n".join(lines) + "\n")
    return ids


@pytest.fixture
def local_job(tmp_path, monkeypatch):
    base_scores = rng.beta(2, 5, 400)
    y = (rng.random(400) < base_scores).astype(int)  # labels cohérents avec les scores
    baseline = {
        "model_version": "test",
        "threshold": 0.4,
        "decision_rate": float((base_scores >= 0.4).mean()),
        "roc_auc": 0.80,
        "cost_per_decision": 0.50,
        "scores": base_scores.tolist(),
    }
    (tmp_path / "baseline.json").write_text(json.dumps(baseline))
    for name, value in {
        "BASELINE_PATH": tmp_path / "baseline.json",
        "PREDICTIONS_PATH": tmp_path / "api.log",
        "ARCHIVE_URI": tmp_path / "archive",
        "LABELS_URI": tmp_path / "labels",
        "REPORTS_URI": tmp_path / "reports",
        "PUSHGATEWAY_URL": "",
        "CT_WEBHOOK_URL": "",
    }.items():
        monkeypatch.setattr(job, name, str(value))
    return tmp_path, y


def test_job_sans_derive_pas_d_alerte(local_job):
    tmp, _ = local_job
    now = datetime(2026, 12, 20, 12, tzinfo=UTC)
    write_log(tmp / "api.log", rng.beta(2, 5, 500), now - timedelta(minutes=5), 0.4)
    out = job.run(now)
    assert out["drift"]["status"] == "ok" and not out["degraded"]
    assert list((tmp / "archive").rglob("*.jsonl"))  # fenêtre archivée pour la vérité terrain


def test_job_drift_d_abord_puis_verite_terrain(local_job):
    """La démo de l'extension : alerte sur les scores tout de suite, dégradation confirmée
    seulement quand les labels (en retard) arrivent."""
    tmp, _ = local_job
    t0 = datetime(2026, 12, 20, 12, tzinfo=UTC)
    scores = rng.beta(5, 2, 500)  # le modèle répond autrement
    ids = write_log(tmp / "api.log", scores, t0 - timedelta(minutes=5), 0.4)
    labels = (rng.random(500) < 0.5).astype(int)  # la réalité ne suit plus les scores
    (tmp / "labels").mkdir()
    arrival = (t0 + timedelta(minutes=30)).isoformat()  # labels publiés 30 min plus tard
    (tmp / "labels" / "l.jsonl").write_text(
        "".join(
            json.dumps({"prediction_id": i, "label": int(lab), "available_at": arrival}) + "\n"
            for i, lab in zip(ids, labels, strict=True)
        )
    )
    early = job.run(t0)
    assert early["drift"]["alert"]
    assert early["ground_truth"]["status"] == "insufficient" and not early["degraded"]

    later = job.run(t0 + timedelta(minutes=45))  # labels arrivés
    assert later["ground_truth"]["labels"] == 500
    assert later["degraded"]


def test_psi_maison_et_evidently_concordent():
    from evidently import DataDefinition, Dataset, Report
    from evidently.metrics import ValueDrift

    dd = DataDefinition(numerical_columns=["probability"])
    for current, drifted in ((rng.beta(2, 5, 1000), False), (rng.beta(5, 2, 1000), True)):
        snap = Report([ValueDrift(column="probability", method="psi", threshold=0.25)]).run(
            Dataset.from_pandas(pd.DataFrame({"probability": current}), data_definition=dd),
            Dataset.from_pandas(pd.DataFrame({"probability": REFERENCE}), data_definition=dd),
        )
        evidently_psi = float(snap.dict()["metrics"][0]["value"])
        ours = pd_mod.psi(REFERENCE, current)
        assert (evidently_psi > 0.25) == (ours > 0.25) == drifted
