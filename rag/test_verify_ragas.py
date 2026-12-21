"""Cas synthétiques dans un répertoire temporaire : aucun export réel n'est écrit."""

import csv
import hashlib
import json

import pytest

from verify_ragas import METRICS, verify_exports


@pytest.fixture
def exports(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    golden = [{"question": f"Question {i}", "ground_truth": f"Référence {i}"} for i in range(5)]
    (tmp_path / "golden_set.json").write_text(json.dumps(golden))
    rows = [
        {
            "user_input": item["question"],
            "reference": item["ground_truth"],
            "response": "Réponse de test",
            "retrieved_contexts": ["A", "B", "C", "D", "E"],
            **dict.fromkeys(METRICS, i / 4),
        }
        for i, item in enumerate(golden)
    ]

    def write(**updates):
        rows[-1].update(updates)
        with (reports / "ragas_results.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        (reports / "ragas_summary.json").write_text(json.dumps(dict.fromkeys(METRICS, 0.5)))
        return tmp_path

    return write


def test_valid_exports(exports):
    assert verify_exports(exports()) == dict.fromkeys(METRICS, 0.5)


@pytest.mark.parametrize(
    "change",
    [
        {"context_precision": ""},
        {"faithfulness": "nan"},
        {"answer_relevancy": "inf"},
        {"context_recall": 0.25},  # Le JSON ne correspond plus au CSV.
        {"reference": "Référence substituée"},
        {"response": " "},
        {"retrieved_contexts": ["A"]},
        {"retrieved_contexts": ["A", "B", "C", "D", '{"ground_truth":"corrigé"}']},
    ],
)
def test_invalid_exports(exports, change):
    with pytest.raises(ValueError):
        verify_exports(exports(**change))


@pytest.mark.parametrize("published", [False, True])
def test_provenance_checks_response_order_and_individual_scores(exports, published):
    root = exports()
    reports = root / "reports"
    proof = {
        "input_sha256": {
            "golden_set.json": hashlib.sha256((root / "golden_set.json").read_bytes()).hexdigest()
        },
        "questions": [
            {
                "question": i,
                "raw_equals_evaluated": True,
                "response_sha256": hashlib.sha256("Réponse de test".encode()).hexdigest(),
                "passages": [{"sha256": hashlib.sha256(t.encode()).hexdigest()} for t in "ABCDE"],
            }
            for i in range(1, 6)
        ],
    }
    if published:
        # Les mêmes contrôles doivent s'appliquer aux valeurs publiques expurgées.
        trace = proof["questions"][-1]
        trace["published_response_sha256"] = trace["response_sha256"]
        trace["response_sha256"] = hashlib.sha256(b"texte brut").hexdigest()
        passage = trace["passages"][0]
        passage["published_sha256"] = passage["sha256"]
        passage["sha256"] = hashlib.sha256(b"extrait brut").hexdigest()
    (reports / "provenance.json").write_text(json.dumps(proof))
    log = reports / "ragas_run.log"
    lines = [f"  [{i + 1}] {m} = {i / 4:.3f}" for i in range(5) for m in METRICS]
    log.write_text("Juge : test\n" + "\n".join(lines))
    verify_exports(root, provenance=True)
    exports(retrieved_contexts=list("BACDE"))
    with pytest.raises(ValueError, match="ordre"):
        verify_exports(root, provenance=True)
    exports(retrieved_contexts=list("ABCDE"), response="Réponse changée")
    with pytest.raises(ValueError, match="réponse"):
        verify_exports(root, provenance=True)
    exports(response="Réponse de test")
    log.write_text(log.read_text().replace("0.250", "0.251"))
    with pytest.raises(ValueError, match="journal"):
        verify_exports(root, provenance=True)
