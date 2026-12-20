"""Contrôles hors ligne des rapports et des droits du Lab 8."""

import json
from pathlib import Path
from unittest import TestCase

import yaml

from src.dataset_config import load_config

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def manifests(name):
    path = ROOT / "k8s" / name
    return {doc["kind"]: doc for doc in yaml.safe_load_all(path.read_text(encoding="utf-8"))}


class TestGovernance(TestCase):
    def test_audit_consistency(self):
        cfg = load_config(ROOT / "dataset.yaml")
        baseline = read_json("reports/fairness_baseline.json")
        mitigation = read_json("reports/fairness_mitigated.json")
        shap = read_json("reports/shap_importance.json")
        for report in (mitigation, shap):
            self.assertEqual(report["model_version"], baseline["model_version"])
            self.assertEqual(report["decision_threshold"], baseline["decision_threshold"])
        columns = {attr.column for attr in cfg.sensitive}
        self.assertEqual(set(shap["importance"]), set(cfg.features))
        self.assertEqual(set(shap["sensitive_ranks"]), columns)
        for report in (baseline, mitigation):
            self.assertEqual(set(report["attributes"]), columns)
        for column in columns:
            strategies = mitigation["attributes"][column]["strategies"]
            self.assertEqual(strategies["champion"]["business_cost"], baseline["business_cost"])
            for name in ("sans_attribut", "exponentiated_gradient"):
                self.assertIs(strategies[name]["uses_attribute_at_prediction"], False)

    def test_scoring_identity(self):
        rbac = manifests("rbac-scoring.yaml")
        account = rbac["ServiceAccount"]
        self.assertIs(account["automountServiceAccountToken"], False)
        path = ROOT / "k8s/overlays/prod/kustomization.yaml"
        overlay = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(account["metadata"]["namespace"], overlay["namespace"])
        names = [
            op["value"]
            for patch in overlay["patches"]
            if patch.get("target", {}).get("kind") == "InferenceService"
            for op in yaml.safe_load(patch["patch"])
            if op["path"] == "/spec/predictor/serviceAccountName"
        ]
        self.assertEqual(names, [account["metadata"]["name"]])

    def test_secret_access(self):
        eso = manifests("mlflow-creds-source.yaml")
        secret = eso["ExternalSecret"]["spec"]["target"]["name"]
        self.assertEqual(secret, "s3-credentials")
        for resources in (eso, manifests("rbac-scoring.yaml")):
            role = resources["Role"]
            binding = resources["RoleBinding"]
            account = resources["ServiceAccount"]["metadata"]
            self.assertEqual(binding["roleRef"]["name"], role["metadata"]["name"])
            self.assertEqual(binding["metadata"]["namespace"], role["metadata"]["namespace"])
            subject = {"kind": "ServiceAccount", "name": account["name"]}
            subject["namespace"] = account["namespace"]
            self.assertEqual(binding["subjects"], [subject])
            self.assertEqual(len(role["rules"]), 1)
            rule = role["rules"][0]
            self.assertEqual(rule["apiGroups"], [""])
            self.assertEqual(rule["resources"], ["secrets"])
            self.assertEqual(rule["resourceNames"], [secret])
            self.assertEqual(rule["verbs"], ["get"])
