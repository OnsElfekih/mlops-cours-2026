# Fichier : monitoring/prediction-drift/job.py
"""Job drift-predictions (CronJob) : ce que le modèle répond, et ce qu'il vaut.

À chaque exécution :
1. lit les prédictions journalisées par l'API sur la fenêtre glissante (Loki, ou un
   fichier JSONL local avec PREDICTIONS_PATH) ;
2. les archive sur S3 (ARCHIVE_URI, une partition par jour) : Loki ne garde les journaux
   que quelques jours, la vérité terrain arrive plus tard ;
3. drift des prédictions : PSI de la distribution des scores et écart du taux de refus,
   comparés à baseline.json (rapport Evidently HTML déposé sur S3) ;
4. vérité terrain différée : labels disponibles (LABELS_URI) rapprochés des prédictions
   archivées par identifiant, ROC AUC et coût métier (FN, FP de dataset.yaml) ;
5. pousse les métriques au Pushgateway (alertes Prometheus) ; si la performance est dégradée
   et CT_WEBHOOK_URL renseigné, appelle directement le webhook de ré-entraînement du Lab 6
   (sinon, c'est l'alerte ct_trigger qui y mène via Alertmanager).

Seuils et fenêtres : config.yaml. Emplacements : variables d'environnement.
ARCHIVE_URI et LABELS_URI acceptent s3://bucket/préfixe ou un dossier local.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

spec = importlib.util.spec_from_file_location("pred_drift", HERE / "pred_drift.py")
pred_drift = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pred_drift)

env = os.environ.get
MODEL_NAME = env("MODEL_NAME", "scoring-model")
SETTINGS_PATH = env("SETTINGS_PATH", str(HERE / "config.yaml"))
BASELINE_PATH = env("BASELINE_PATH", str(HERE / "baseline.json"))
DATASET_CONFIG = env("DATASET_CONFIG", str(ROOT / "dataset.yaml"))
LOKI_URL = env("LOKI_URL", "http://loki.monitoring:3100")
LOKI_QUERY = env(
    "LOKI_QUERY", '{namespace="scoring", container="kserve-container"} |= `"event":"prediction"`'
)
PREDICTIONS_PATH = env("PREDICTIONS_PATH", "")  # JSONL local au lieu de Loki
MAX_ROWS = int(env("MAX_ROWS", "20000"))
ARCHIVE_URI = env("ARCHIVE_URI", "s3://monitoring/predictions")
LABELS_URI = env("LABELS_URI", "s3://monitoring/ground-truth")
REPORTS_URI = env("REPORTS_URI", "s3://monitoring/prediction-drift-reports")
PUSHGATEWAY_URL = env("PUSHGATEWAY_URL", "prometheus-pushgateway.monitoring:9091")
PUSH_JOB = env("PUSH_JOB", "scoring-prediction-drift")
CT_WEBHOOK_URL = env("CT_WEBHOOK_URL", "")
CT_WEBHOOK_TOKEN = env("CT_WEBHOOK_TOKEN", "")


# --- Stockage : S3 ou dossier local ------------------------------------------------------
def _s3():
    import boto3  # AWS_ENDPOINT_URL, AWS_ACCESS_KEY_ID... (Secret s3-credentials)

    return boto3.client("s3")


def put_text(uri: str, name: str, text: str, content_type: str = "application/x-ndjson") -> str:
    if uri.startswith("s3://"):
        u, s3 = urlparse(uri), _s3()
        try:
            s3.head_bucket(Bucket=u.netloc)
        except s3.exceptions.ClientError:
            s3.create_bucket(Bucket=u.netloc)
        key = f"{u.path.strip('/')}/{name}".lstrip("/")
        s3.put_object(Bucket=u.netloc, Key=key, Body=text.encode(), ContentType=content_type)
        return f"s3://{u.netloc}/{key}"
    path = Path(uri) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def read_texts(uri: str, prefix: str = "") -> list[str]:
    """Contenu de tous les fichiers .jsonl sous uri/prefix (vide si rien n'existe encore)."""
    if uri.startswith("s3://"):
        u, s3 = urlparse(uri), _s3()
        base = f"{u.path.strip('/')}/{prefix}".lstrip("/")
        out = []
        try:
            for page in s3.get_paginator("list_objects_v2").paginate(Bucket=u.netloc, Prefix=base):
                for obj in page.get("Contents", []):
                    if obj["Key"].endswith(".jsonl"):
                        body = s3.get_object(Bucket=u.netloc, Key=obj["Key"])["Body"].read()
                        out.append(body.decode())
        except s3.exceptions.NoSuchBucket:
            return []
        return out
    root = Path(uri) / prefix
    if not root.exists():
        return []
    return [p.read_text(encoding="utf-8") for p in sorted(root.rglob("*.jsonl"))]


# --- Sources ----------------------------------------------------------------------------
def fetch_lines(window_minutes: int) -> list[str]:
    if PREDICTIONS_PATH:
        return Path(PREDICTIONS_PATH).read_text(encoding="utf-8").splitlines()
    end_ns = time.time_ns()
    start_ns = end_ns - window_minutes * 60 * 10**9
    lines: list[str] = []
    with httpx.Client(base_url=LOKI_URL, timeout=30.0) as client:
        while len(lines) < MAX_ROWS:  # 5 000 lignes au plus par requête : pagination
            r = client.get(
                "/loki/api/v1/query_range",
                params={
                    "query": LOKI_QUERY,
                    "start": start_ns,
                    "end": end_ns,
                    "limit": 5000,
                    "direction": "backward",
                },
            )
            r.raise_for_status()
            entries = [v for s in r.json()["data"]["result"] for v in s["values"]]
            if not entries:
                break
            lines += [line for _, line in entries]
            end_ns = min(int(ts) for ts, _ in entries) - 1
            if len(entries) < 5000:
                break
    return lines[:MAX_ROWS]


def to_jsonl(df: pd.DataFrame) -> str:
    out = df.assign(ts=df["ts"].map(lambda t: t.isoformat()))
    return "".join(
        json.dumps({"event": "prediction", **rec}, ensure_ascii=False) + "\n"
        for rec in out.to_dict("records")
    )


def read_archive(now: datetime, hours: int) -> pd.DataFrame:
    days = {(now - timedelta(hours=h)).date() for h in range(0, hours + 1)}
    texts = [t for d in sorted(days) for t in read_texts(ARCHIVE_URI, f"date={d.isoformat()}")]
    df = pred_drift.read_prediction_log(line for t in texts for line in t.splitlines())
    return df[df["ts"] >= now - timedelta(hours=hours)]


def read_labels(now: datetime) -> pd.DataFrame:
    """Labels déjà arrivés : available_at <= maintenant (vérité terrain différée)."""
    recs = [json.loads(line) for t in read_texts(LABELS_URI) for line in t.splitlines() if line]
    df = pd.DataFrame(recs, columns=["prediction_id", "label", "available_at"])
    if df.empty:
        return df
    df["available_at"] = pd.to_datetime(df["available_at"], utc=True)
    return df[df["available_at"] <= now]


# --- Rapport, métriques, ré-entraînement ------------------------------------------------
def evidently_report(reference_scores, window: pd.DataFrame, threshold: float, stamp: str):
    from evidently import DataDefinition, Dataset, Report
    from evidently.metrics import ValueDrift

    dd = DataDefinition(numerical_columns=["probability"])
    snapshot = Report([ValueDrift(column="probability", method="psi", threshold=threshold)]).run(
        Dataset.from_pandas(window[["probability"]], data_definition=dd),
        Dataset.from_pandas(pd.DataFrame({"probability": reference_scores}), data_definition=dd),
    )
    if not REPORTS_URI:
        return None
    html = snapshot.get_html_str(as_iframe=False)
    return put_text(REPORTS_URI, f"prediction-drift-{stamp}.html", html, "text/html")


def push_metrics(values: dict[str, float | None]) -> None:
    from prometheus_client import CollectorRegistry, Gauge, push_to_gateway

    registry = CollectorRegistry()
    for name, value in values.items():
        if value is not None:  # pas de série plutôt qu'une valeur inventée
            Gauge(name, name.replace("_", " "), ["model"], registry=registry).labels(
                model=MODEL_NAME
            ).set(float(value))
    push_to_gateway(PUSHGATEWAY_URL, job=PUSH_JOB, registry=registry)
    print(f"Métriques poussées vers {PUSHGATEWAY_URL} (job={PUSH_JOB})")


def trigger_ct(reasons: list[str], summary: dict) -> None:
    body = {
        "source": "prediction-drift",
        "model": MODEL_NAME,
        "reasons": reasons,
        "drift_share": 1.0,  # champ lu par le webhook du Lab 6
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "summary": summary,
    }
    headers = {"Authorization": f"Bearer {CT_WEBHOOK_TOKEN}"} if CT_WEBHOOK_TOKEN else {}
    r = httpx.post(CT_WEBHOOK_URL, json=body, headers=headers, timeout=30.0)
    print(f"Webhook CT {CT_WEBHOOK_URL} -> HTTP {r.status_code} {r.text[:300]}")
    r.raise_for_status()


def run(now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    settings = pred_drift.load_settings(SETTINGS_PATH)
    baseline = json.loads(Path(BASELINE_PATH).read_text())
    costs = yaml.safe_load(Path(DATASET_CONFIG).read_text())["metrics"]["cost_matrix"]
    s = settings["score_drift"]

    # 1-2. Fenêtre glissante, archivée pour la vérité terrain
    log = pred_drift.read_prediction_log(fetch_lines(s["window_minutes"]), strict=False)
    window = log[log["ts"] >= now - timedelta(minutes=s["window_minutes"])]
    versions = sorted(set(window["model_version"].astype(str)))
    mismatch = bool(versions) and versions != [baseline["model_version"]]
    if len(window):
        archived = put_text(
            ARCHIVE_URI,
            f"date={now.date().isoformat()}/predictions-{stamp}.jsonl",
            to_jsonl(window),
        )
        print(f"Archive : {len(window)} prédictions -> {archived}")
    print(
        f"Fenêtre {s['window_minutes']} min : {len(window)} prédictions "
        f"({log.attrs.get('invalid', 0)} sans identifiant ignorées), modèle(s) {versions}"
    )
    if mismatch:
        print(f"⚠ référence du modèle v{baseline['model_version']} : régénérer baseline.json")

    # 3. Drift des prédictions
    drift = pred_drift.score_window(baseline["scores"], window, baseline["decision_rate"], settings)
    report = None
    if drift["status"] != "insufficient":
        report = evidently_report(baseline["scores"], window, s["psi_threshold"], stamp)
        print(
            f"PSI des scores {drift['psi']:.3f} (seuil {s['psi_threshold']}) · taux de refus "
            f"{drift['decision_rate']:.1%} vs {baseline['decision_rate']:.1%} -> {drift['status']}"
        )
    else:
        print(f"Moins de {s['min_rows']} prédictions : drift non calculé.")

    # 4. Vérité terrain différée
    g = settings["ground_truth"]
    history = read_archive(now, g["window_hours"])
    gt = pred_drift.join_ground_truth(history, read_labels(now))
    perf = pred_drift.performance(
        gt["joined"], costs["false_negative"], costs["false_positive"], settings
    )
    degraded = pred_drift.degraded(perf, baseline, settings)
    if perf["status"] == "ok":
        auc = "n/a" if perf["roc_auc"] is None else f"{perf['roc_auc']:.3f}"
        print(
            f"Vérité terrain : {perf['labels']} labels (couverture {gt['coverage']:.0%}), "
            f"ROC AUC {auc} vs {baseline['roc_auc']:.3f}, coût/décision "
            f"{perf['cost_per_decision']:.3f} vs {baseline['cost_per_decision']:.3f}"
            + (" -> DÉGRADÉ" if degraded else "")
        )
    else:
        print(f"Vérité terrain : {perf['labels']} labels, moins de {g['min_labels']} : en attente.")

    summary = {
        "window_rows": len(window),
        "drift": {k: v for k, v in drift.items()},
        "ground_truth": {k: v for k, v in perf.items()}
        | {"coverage": gt["coverage"], "unknown_labels": gt["unknown_labels"]},
        "degraded": degraded,
        "baseline_mismatch": mismatch,
        "report": report,
    }
    if PUSHGATEWAY_URL:
        push_metrics(
            {
                "ml_prediction_window_rows": len(window),
                "ml_prediction_log_invalid_rows": log.attrs.get("invalid", 0),
                "ml_prediction_score_psi": drift.get("psi"),
                "ml_prediction_psi_threshold": s["psi_threshold"],
                "ml_prediction_decision_rate": drift.get("decision_rate"),
                "ml_prediction_decision_rate_reference": baseline["decision_rate"],
                "ml_prediction_decision_rate_shift": drift.get("decision_rate_shift"),
                "ml_prediction_rate_shift_threshold": s["decision_rate_max_shift"],
                "ml_prediction_drift_detected": int(drift["alert"]),
                "ml_prediction_baseline_mismatch": int(mismatch),
                "ml_ground_truth_labels": perf["labels"],
                "ml_ground_truth_coverage": gt["coverage"],
                "ml_ground_truth_unknown_labels": gt["unknown_labels"],
                "ml_ground_truth_roc_auc": perf.get("roc_auc"),
                "ml_ground_truth_roc_auc_reference": baseline["roc_auc"],
                "ml_ground_truth_cost_per_decision": perf.get("cost_per_decision"),
                "ml_ground_truth_cost_per_decision_reference": baseline["cost_per_decision"],
                "ml_performance_degraded": int(degraded),
                "ml_prediction_drift_last_run_timestamp_seconds": now.timestamp(),
            }
        )

    # Ré-entraînement seulement quand la vérité terrain confirme : un drift des scores seul
    # prévient (alerte), il ne prouve pas que le modèle se trompe (voir l'ADR).
    if degraded and CT_WEBHOOK_URL:
        trigger_ct(["performance"], {"psi": drift.get("psi"), "roc_auc": perf.get("roc_auc")})
    elif degraded:
        print(
            "Performance dégradée : ré-entraînement via Alertmanager (ct_trigger), "
            "pas de webhook direct."
        )
    return summary


if __name__ == "__main__":
    run()
    sys.exit(0)
