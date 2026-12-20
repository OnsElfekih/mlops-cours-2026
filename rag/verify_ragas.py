"""Vérifie les exports du lab hors ligne, sans importer la chaîne ni lancer de juge."""

import argparse
import ast
import csv
import hashlib
import json
import math
import re
from pathlib import Path

METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")


def verify_provenance(root: Path, rows: list[dict]) -> None:
    """Compare le lot publié aux empreintes Phoenix et au journal du dernier run."""
    reports = root / "reports"
    proof = json.loads((reports / "provenance.json").read_text(encoding="utf-8"))
    for name, checksum in proof["input_sha256"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Entrée différente de celle auditée : {name}")
    log = (reports / "ragas_run.log").read_text(encoding="utf-8").rsplit("Juge :", 1)[-1]
    entries = re.findall(r"^\s*\[(\d+)\] (\w+) = (\S+)", log, re.MULTILINE)
    if len(entries) != len(rows) * len(METRICS):
        raise ValueError("Journal du juge incomplet ou dupliqué")
    logged = {(int(i), key): value for i, key, value in entries}
    for i, (row, trace) in enumerate(zip(rows, proof["questions"], strict=True), 1):
        if trace["question"] != i or not trace["raw_equals_evaluated"]:
            raise ValueError(f"Q{i} : trace non concordante")
        # L'archive publique distingue les empreintes expurgées des empreintes brutes.
        expected = trace.get("published_response_sha256", trace["response_sha256"])
        if hashlib.sha256(row["response"].encode()).hexdigest() != expected:
            raise ValueError(f"Q{i} : réponse différente de l'archive")
        texts = ast.literal_eval(row["retrieved_contexts"])
        if [hashlib.sha256(t.encode()).hexdigest() for t in texts] != [
            p.get("published_sha256", p["sha256"]) for p in trace["passages"]
        ]:
            raise ValueError(f"Q{i} : passages ou ordre différents de l'archive")
        for metric in METRICS:
            if logged.get((i, metric)) != f"{float(row[metric]):.3f}":
                raise ValueError(f"Q{i} : écart avec le journal pour {metric}")
    print("Empreintes, réponses, ordre des passages et scores du journal concordants")


def verify_exports(root: Path, *, provenance: bool = False) -> dict[str, float]:
    """Contrôle le lot évalué, les passages, les mesures et leurs moyennes."""
    reports = root / "reports"
    golden = json.loads((root / "golden_set.json").read_text(encoding="utf-8"))
    summary = json.loads((reports / "ragas_summary.json").read_text(encoding="utf-8"))
    with (reports / "ragas_results.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not 5 <= len(rows) <= len(golden):
        raise ValueError(f"Nombre de questions inattendu : {len(rows)}")

    scores = {metric: [] for metric in METRICS}
    for i, row in enumerate(rows, 1):
        expected = golden[i - 1]
        if (row["user_input"], row["reference"]) != (
            expected["question"],
            expected["ground_truth"],
        ):
            raise ValueError(f"Q{i} : question ou référence différente du jeu d'origine")
        if not (row["response"] or "").strip():
            raise ValueError(f"Q{i} : réponse vide")
        # pandas exporte la liste Python des passages en texte, pas en JSON.
        passages = ast.literal_eval(row["retrieved_contexts"])
        if not isinstance(passages, list) or len(passages) != 5:
            raise ValueError(f"Q{i} : cinq passages attendus")
        for text in passages:
            if not isinstance(text, str) or not text.strip() or '"ground_truth":' in text:
                raise ValueError(f"Q{i} : passage vide, invalide ou contenant le corrigé")
        for metric in METRICS:
            try:
                value = float(row[metric])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Q{i} : mesure absente ou invalide pour {metric}") from exc
            if not math.isfinite(value):
                raise ValueError(f"Q{i} : valeur non finie pour {metric}")
            scores[metric].append(value)

    means = {k: round(sum(values) / len(rows), 3) for k, values in scores.items()}
    if means != summary:
        raise ValueError(f"Résumé JSON incohérent avec les moyennes du CSV : {means}")
    if provenance:
        verify_provenance(root, rows)
    print(
        f"{len(rows)} questions, {len(rows) * len(METRICS)} mesures finies, CSV et JSON cohérents"
    )
    return means


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provenance", action="store_true", help="Contrôler le lot archivé")
    args = parser.parse_args()
    try:
        averages = verify_exports(Path(__file__).resolve().parent, provenance=args.provenance)
    except (OSError, ValueError, SyntaxError, KeyError) as error:
        raise SystemExit(f"Validation impossible : {error}") from error
    print(json.dumps(averages, indent=2))
    if not averages["faithfulness"] > 0.70:
        raise SystemExit("Fidélité insuffisante : moyenne arrondie attendue > 0,70")
