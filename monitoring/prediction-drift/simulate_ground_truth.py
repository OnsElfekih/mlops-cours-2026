# Fichier : monitoring/prediction-drift/simulate_ground_truth.py
"""Simulateur de vérité terrain différée : demandes du jeu de test, labels en retard.

En crédit, on ne sait qu'un client fait défaut que des mois après la décision. Ici :
1. on envoie à l'API des demandes de data/processed/test.csv (option : dérive des features,
   comme monitoring/traffic.py) et on garde le prediction_id que l'API renvoie ;
2. on écrit le vrai label de chaque demande avec une date de disponibilité future
   (available_at = maintenant + un retard tiré entre --delay-min et --delay-max) ;
3. le job ne rapproche que les labels déjà « arrivés » : la performance réelle apparaît
   avec retard, après le drift des prédictions.

--concept-drift P simule un changement du monde (récession) : une part P des bons clients
acceptés fait finalement défaut. Les features ne bougent pas, seule la réalité change :
c'est le cas que seul le suivi de la vérité terrain peut voir.

  ISVC_HOST=scoring-model-predictor.scoring.example.com \\
    uv run python monitoring/prediction-drift/simulate_ground_truth.py --n 600
  uv run python monitoring/prediction-drift/simulate_ground_truth.py \\
    --url http://localhost:8000 --labels-uri local_outputs/ground-truth --mode drift
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.append(str(ROOT))
from src.dataset_config import load_config  # noqa: E402


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


traffic = load("traffic", ROOT / "monitoring" / "traffic.py")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default=os.getenv("SCORING_URL", "http://localhost:30080"))
    p.add_argument("--host-header", default=os.getenv("ISVC_HOST", ""))
    p.add_argument("--n", type=int, default=600, help="demandes à envoyer")
    p.add_argument("--batch", type=int, default=20)
    p.add_argument("--mode", choices=["normal", "drift"], default="normal")
    p.add_argument("--drift", action="append", default=[], metavar="COLONNE=VALEUR")
    p.add_argument("--factor", type=float, default=1.5)
    p.add_argument("--concept-drift", type=float, default=0.0, metavar="P")
    p.add_argument("--delay-min", type=float, default=5.0, help="minutes")
    p.add_argument("--delay-max", type=float, default=30.0, help="minutes")
    p.add_argument(
        "--labels-uri", default=os.getenv("LABELS_URI", "s3://monitoring/ground-truth")
    )
    p.add_argument("--data", default=str(ROOT / "data" / "processed" / "test.csv"))
    p.add_argument("--seed", type=int, default=7)
    return p.parse_args(argv)


def delayed_labels(
    ids: list[str],
    labels: np.ndarray,
    decisions: np.ndarray,
    now: datetime,
    args,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Labels à publier, avec retard et (option) changement du monde."""
    labels = labels.copy()
    if args.concept_drift > 0:
        accepted_good = (labels == 0) & (decisions == 0)
        labels[accepted_good & (rng.random(len(labels)) < args.concept_drift)] = 1
    delays = rng.uniform(args.delay_min, args.delay_max, len(ids))
    return pd.DataFrame(
        {
            "prediction_id": ids,
            "label": labels.astype(int),
            "available_at": [
                (now + timedelta(minutes=float(d))).isoformat(timespec="seconds") for d in delays
            ],
        }
    )


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_config(ROOT / "dataset.yaml")
    rng = np.random.default_rng(args.seed)
    data = pd.read_csv(args.data)
    y = (data[cfg.target].astype(str) == str(cfg.positive_class)).astype(int).to_numpy()
    spec = traffic.drift_spec(cfg, args)
    url = args.url.rstrip("/") + "/predict"
    headers = {"Host": args.host_header} if args.host_header else {}

    ids: list[str] = []
    truth: list[int] = []
    decisions: list[int] = []
    with httpx.Client(headers=headers, timeout=10.0) as client:
        for start in range(0, args.n, args.batch):
            idx = rng.integers(0, len(data), size=min(args.batch, args.n - start))
            batch = traffic.apply_drift(cfg, data.iloc[idx][cfg.features], spec)
            r = client.post(url, json={"instances": traffic.to_instances(batch)})
            r.raise_for_status()
            preds = r.json()["predictions"]
            if "prediction_id" not in preds[0]:
                raise SystemExit("L'API ne renvoie pas de prediction_id : déployer l'extension.")
            ids += [p["prediction_id"] for p in preds]
            decisions += [p["prediction"] for p in preds]
            truth += y[idx].tolist()

    now = datetime.now(UTC)
    out = delayed_labels(ids, np.array(truth), np.array(decisions), now, args, rng)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    job = load("pred_drift_job", HERE / "job.py")
    text = "".join(json.dumps(rec) + "\n" for rec in out.to_dict("records"))
    where = job.put_text(args.labels_uri, f"labels-{stamp}.jsonl", text)
    print(
        f"{len(ids)} demandes envoyées ({args.mode}"
        + (f", dérive {spec}" if spec else "")
        + (f", concept drift {args.concept_drift:.0%}" if args.concept_drift else "")
        + f") · labels disponibles entre +{args.delay_min:g} et +{args.delay_max:g} min -> {where}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
