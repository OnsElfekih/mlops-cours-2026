# Lab 8 — Comparaison des audits du binôme

| Contrôle | Ons, [PR 31](https://github.com/OnsElfekih/mlops-cours-2026/pull/31) | Eya, [PR 36](https://github.com/OnsElfekih/mlops-cours-2026/pull/36) |
|---|---|---|
| Champion du registre local | v13 | v14 |
| Seuil sur 200 dossiers | 0,3182 | 0,3182 |
| Coût et taux de refus | 105 et 58,5 % | 105 et 58,5 % |
| Coût sous contrainte pour l’âge | 113 | 116 |
| Trivy HIGH + CRITICAL avant et après | 61 → 17 | 51 → 19 |
| Contrôle sur la branche d’origine | [29/29](check-m8-final.txt) | [29/29](check-m8-final-eya.txt) |

## Modèle et méthode

Les [métadonnées ONNX](../../packaging/model/metadata.json) identifient la v13.
La [fiche modèle](../../model-card/model-card.md), les résultats d’équité et les
explications SHAP à la racine de `reports/` suivent cette version.
Les registres MLflow sont locaux. Des scores égaux ne suffisent pas à établir
l’identité des deux modèles.

Eya a évalué [la v14](eya-v14/fairness_baseline.json) et ses
[explications SHAP](eya-v14/shap_importance.json). Dans son
[essai de réduction des écarts](eya-v14/fairness_mitigated.json),
ExponentiatedGradient recevait toutes les colonnes du champion malgré
l’indicateur `uses_attribute_at_prediction=false`. Cette archive conserve
le résultat d’origine. La version commune reprend le prétraitement d’Ons
et retire la colonne étudiée à l’entraînement et à la prédiction. Les groupes
restent disponibles pour la contrainte pendant l’entraînement. Les autres
colonnes peuvent encore révéler le groupe. Les coûts des deux variantes
ne permettent donc pas d’isoler un effet de version.

## Sécurité et livraison

La construction distroless retire pip du venv avant la copie dans le runtime.
Eya a utilisé une base Trivy en cache et des wheels locales. Les deux
comparaisons portent sur des environnements différents. Les chiffres archivés
précèdent la consolidation et les dernières évolutions de l’API.

Le correctif de production affecte uniquement `scoring-sa` à l’InferenceService.
Conserver les images et la configuration canary du socle. Vérifier la présence
de ce compte dans le namespace scoring avant toute synchronisation Argo CD.
Eya a signalé une release Helm ESO en échec malgré des pods disponibles.
Vérifier le SecretStore et l’ExternalSecret sur chaque cluster.

## Vérification sur la branche commune

1. Exécuter `uv sync --locked` et `uv run pytest -q tests/test_m8_governance.py tests/test_k8s.py`.
2. Vérifier la version du champion et son seuil dans le registre local. Si le
   champion diffère, suivre les consignes du [Lab 8](../../labs/m8-governance/README.md)
   dans une copie de travail séparée, sans publier les rapports locaux.
3. Reconstruire l’image durcie avec le code du socle et vérifier ses scans.
4. Exécuter `make check-m8` avec les services disponibles et contrôler la
   révision réellement déployée par Argo CD. Les deux journaux historiques ne
   valident pas le déploiement de cette branche.
