# Optimisation des hyperparamètres avec Optuna et Kubeflow

Ons Elfekih · `ext/hpo` · Niveau 2 sur 3 · Compétences C1 et C2

## Objectif et choix technique

Sur German Credit, peut-on réduire le nombre d’entraînements sans dégrader la ROC-AUC en validation croisée ? Pour la régression logistique, j’ai retenu Optuna. Son algorithme TPE s’appuie sur les essais précédents pour proposer une valeur de régularisation `C` entre 0,001 et 100 sur une échelle logarithmique, ainsi qu’une pondération des classes (`None` ou `balanced`). Le MedianPruner interrompt les essais peu prometteurs avant le dernier pli.

## Intégration au pipeline

Après validation et préparation des données, Kubeflow initialise une étude PostgreSQL et un run parent MLflow. Il répartit 20 essais entre trois tâches simultanées au maximum. Chaque tâche consigne ses paramètres, son état et ses métriques dans un run enfant. La synthèse retient le meilleur essai terminé. L’empreinte du fichier d’entraînement permet de vérifier les données utilisées.

Le workflow `hpo-parallel-5rmjd` a terminé sans échec. PostgreSQL et MLflow concordent sur 16 essais complets et 4 arrêts anticipés. L’essai 13 obtient une ROC-AUC moyenne de 0,777154 avec `C = 0,046747` et `class_weight = balanced`.

## Comparaison avec la recherche par grille

Pour isoler l’effet de la méthode de recherche, j’ai comparé les deux méthodes en séquentiel sur les 800 observations d’entraînement, avec les mêmes trois plis stratifiés, la graine 42 et 20 essais par méthode.

| Méthode | Plis calculés | Durée | Meilleure ROC-AUC moyenne |
|---|---:|---:|---:|
| Grille | 60 | 1,729 s | 0,7777585 |
| Optuna | 51 | 1,370 s | 0,7777574 |

Optuna a évité 9 entraînements sur 60 (15 %). L’écart de ROC-AUC est d’environ −0,000001. La durée a diminué de 20,74 % sur cette mesure unique. Il faudrait répéter le benchmark avec plusieurs graines pour estimer la variabilité du gain.

## Décision et validation

Sur les 200 dossiers de test au seuil de 0,3182, le modèle issu du workflow atteint une ROC-AUC de 0,8089 contre 0,8026 pour le champion v13. Son coût métier passe toutefois de 105 à 119. Le critère de coût bloque donc sa promotion. Le candidat v15 issu d’une étude antérieure atteint un coût de 104, mais les écarts de taux d’acceptation entre groupes nécessitent une revue. Le champion reste en place.

Sur un clone neuf du commit `9b5f299`, l’installation avec `uv sync --locked`, les 15 tests HPO et la compilation Kubeflow ont réussi. GitHub Actions a également validé les 15 tests portant sur la configuration, l’arrêt anticipé et le budget de recherche. La reproduction sur un second cluster reste à vérifier.

[ADR 0001](adr/0001-optuna-hpo-distribue.md) · [Étude Kubeflow](../reports/hpo/v106/analysis/comparison.json) · [Benchmark](../reports/hpo/benchmark/20261220-120527-d618c4d5/summary.json) · [Audit de gouvernance](../reports/hpo/governance/governance_audit.json)
