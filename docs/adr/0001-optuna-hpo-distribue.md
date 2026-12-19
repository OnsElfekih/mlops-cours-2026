# ADR-0001 — Optimiser les hyperparamètres avec Optuna

- Statut : proposé
- Date : 2026-12-19
- Auteur : @OnsElfekih
- Périmètre : extension ext/hpo

## Contexte

Le socle MLOps utilise une recherche par grille.
Cette méthode a produit 22 runs MLflow, dont 8 pour
la régression logistique.

L'objectif est d'automatiser la recherche,
limiter les calculs inutiles, distribuer les essais
et conserver leur traçabilité.

## Options envisagées

| Option | Avantages | Limites |
|---|---|---|
| Grid Search | Simplicité, reproductibilité | Grille fixe |
| Optuna | TPE, pruning, persistance, intégration Python | Ordre des essais parallèle non déterministe |
| Katib | Intégration Kubernetes | Infrastructure supplémentaire |

## Décision

Utiliser Optuna avec TPESampler et MedianPruner,
Kubeflow Pipelines pour l'orchestration,
PostgreSQL pour la persistance et MLflow
pour la traçabilité.

Le budget est de 20 essais par étude, avec
3 plis de validation croisée et un maximum
de 3 workers simultanés.

## Résultats historiques

- Première étude : 11 COMPLETE, 9 PRUNED.
- Étude KFP v1 : 15 COMPLETE, 5 PRUNED.
- Aucun essai PostgreSQL en échec.
- Meilleur ROC-AUC CV : 0.777646.
- Importance de C : 71.54 % et 91.06 %.
- Candidat MLflow : scoring-model version 15.
- ROC-AUC test du candidat : 0.8075.
- Coût métier au seuil de référence : 104 contre 108.
- Champion version 13 conservé.

## Conséquences

La recherche devient configurable, distribuée
et traçable.

L'extension ne garantit pas une amélioration
du ROC-AUC par rapport au socle.

Les résultats historiques ne constituent pas
une comparaison contrôlée entre Grid Search et Optuna.
Aucun gain de temps comparable n'a été mesuré.

La reproductibilité des plis et de la configuration
est contrôlée. La recherche distribuée peut produire
des résultats différents selon l'ordre des essais.

## Vérification

- 11 tests unitaires validés.
- Compilation du pipeline Kubeflow réussie.
- Image HPO 1.0.6 construite et vérifiée.
- 40 essais PostgreSQL historiques conservés.
- 20 runs enfants et 11 artefacts MLflow vérifiés.
- Validation ONNX du candidat v15 sur 200 observations.

La validation de bout en bout de la version 1.0.6
reste à effectuer après autorisation de relancer
une expérience.
