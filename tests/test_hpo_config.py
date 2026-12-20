"""Tests sans Optuna, MLflow ou entraînement."""

import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from hpo.config import (
    load_hpo,
    new_study_name,
    protocol,
    protocol_sha256,
    require_protocol,
)


class TestHPOConfig(unittest.TestCase):
    def setUp(self):
        self.hpo = load_hpo()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "train.csv"
        self.path.write_text("x,y\n1,0\n", encoding="utf-8")
        self.cfg = SimpleNamespace(primary_metric="roc_auc", random_state=42)

    def test_config(self):
        self.assertEqual(self.hpo["model"], "logistic_regression")
        self.assertGreaterEqual(self.hpo["n_trials"], 1)
        self.assertGreaterEqual(self.hpo["parallelism"], 1)

    def test_invalid_budget(self):
        self.hpo["n_trials"] = 0
        path = Path(self.tmp.name) / "params.yaml"
        path.write_text(yaml.safe_dump({"hpo": self.hpo}))
        with self.assertRaises(ValueError):
            load_hpo(path)

    def test_invalid_folds(self):
        with self.assertRaises(ValueError):
            protocol(self.hpo, self.cfg, self.path, 1, 20)

    def test_unique_names(self):
        self.assertNotEqual(new_study_name("study"), new_study_name("study"))
        self.assertEqual(new_study_name("study", "run-id"), "study-run-id")

    def test_spec(self):
        spec = protocol(self.hpo, self.cfg, self.path, 3, 20)
        self.assertEqual(spec["direction"], "maximize")
        self.assertEqual(spec["budget"], 20)
        self.assertEqual(spec["folds"], 3)
        require_protocol(copy.deepcopy(spec), spec)
        self.assertEqual(protocol_sha256(copy.deepcopy(spec)), protocol_sha256(spec))

    def test_minimize(self):
        self.cfg.primary_metric = "business_cost"
        self.assertEqual(protocol(self.hpo, self.cfg, self.path, 3, 20)["direction"], "minimize")

    def test_different_budget(self):
        spec = protocol(self.hpo, self.cfg, self.path, 3, 20)
        other = protocol(self.hpo, self.cfg, self.path, 3, 21)
        with self.assertRaises(ValueError):
            require_protocol(spec, other)

    def test_different_dataset(self):
        spec = protocol(self.hpo, self.cfg, self.path, 3, 20)
        self.path.write_text("x,y\n2,1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            require_protocol(spec, protocol(self.hpo, self.cfg, self.path, 3, 20))

    def test_historical_protocol_is_not_invented(self):
        with self.assertRaises(ValueError):
            require_protocol(None, protocol(self.hpo, self.cfg, self.path, 3, 20))


if __name__ == "__main__":
    unittest.main()
