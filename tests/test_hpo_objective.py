"""Tests de contrôle du pruning, avec modèle et métriques simulés."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

import numpy as np
import optuna
import pandas as pd

from hpo.config import load_hpo
from hpo.search import objective


class TestObjective(TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(primary_metric="roc_auc", random_state=42)
        self.hpo = load_hpo()
        self.X = pd.DataFrame({"x": range(12)})
        self.y = pd.Series([0, 1] * 6)
        self.trial = MagicMock()
        self.trial.suggest_float.return_value = 0.1
        self.trial.suggest_categorical.return_value = None
        self.model = MagicMock()
        self.model.predict_proba.side_effect = lambda X: np.tile([0.5, 0.5], (len(X), 1))
        for name, replacement in (
            ("build_model", self.model),
            ("decision_threshold", 0.3),
            ("compute_metrics", {"roc_auc": 0.75, "business_cost": 5}),
        ):
            patcher = patch(f"hpo.search.{name}", return_value=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_final_fold_not_pruned(self):
        self.trial.should_prune.side_effect = [False, False, True]
        result = objective(self.trial, self.cfg, self.X, self.y, 3, self.hpo)
        self.assertEqual(result, 0.75)
        self.assertEqual(self.model.fit.call_count, 3)
        self.assertEqual(self.trial.should_prune.call_count, 2)
        self.trial.set_user_attr.assert_any_call("cv_business_cost", 5.0)

    def test_early_pruning(self):
        self.trial.should_prune.return_value = True
        with self.assertRaises(optuna.TrialPruned):
            objective(self.trial, self.cfg, self.X, self.y, 3, self.hpo)
        self.assertEqual(self.model.fit.call_count, 1)
        self.trial.set_user_attr.assert_any_call("cv_partial_business_cost", 5.0)
        self.assertNotIn(
            "cv_business_cost", [c.args[0] for c in self.trial.set_user_attr.call_args_list]
        )
