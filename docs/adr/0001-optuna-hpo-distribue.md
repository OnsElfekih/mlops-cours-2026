# ADR-0001 — Optimiser les hyperparamètres avec Optuna

- Statut : accepté
- Date : 2026-12-19
- Auteur : @OnsElfekih
- Relu par : @Eya0519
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
Un benchmark contrôlé a ensuite été réalisé le 20 décembre 2026.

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

La version 1.0.6 a été validée de bout en bout le 20 décembre 2026.


## Validation finale du 20 décembre 2026

Optuna est retenu pour le développement individuel
de l'extension, en attente de la revue du binôme.

Le benchmark contrôlé utilise 20 essais par méthode,
3 plis, le même dataset et un seul thread.

| Indicateur | Grid Search | Optuna |
|---|---:|---:|
| Folds calculés | 60 | 51 |
| Temps en secondes | 1.729003 | 1.370333 |
| ROC-AUC CV | 0.777758491 | 0.777757413 |
| Coût métier CV | 149 | 147.333333 |

Conséquences observées :

- 15 % de calculs sur les folds évités.
- 20.74 % de réduction du temps sur une exécution.
- Écart de ROC-AUC CV de -0.000001078.
- 60 essais PostgreSQL conservés, aucun en échec.
- 40 essais de benchmark réalisés en mémoire.
- Traçabilité des résultats dans MLflow.

La mesure du temps reste indicative.
Katib n'a pas été benchmarké expérimentalement.

L'optimisation ne garantit pas l'équité ni la
promotion du modèle.

Le candidat v15 satisfait les critères de
performance du Lab 6 mais nécessite une revue
d'équité. Le candidat 1.0.6 est refusé sur le coût.

Les alias champion, challenger et optuna-candidate
restent inchangés.

La validation commune est enregistrée le 31 décembre 2026 dans le cadre de la PR #42.

Preuves :

- Benchmark MLflow : e3a822ecd6a940d8984693954f4e15b2.
- Gouvernance MLflow : 696847b1e6a642ab96d57ea38cdd65b4.
- Rapports versionnés dans reports/hpo/.


## Validation technique finale

Date : 20 décembre 2026.

- Tests spécifiques HPO : 15/15.
- Suite complète du projet : 65/65.
- Aucun échec.
- Durée de la suite complète : 11.05 secondes.
- 11 avertissements de dépréciation des dépendances.
- Ruff : aucun problème sur les fichiers HPO livrés.
- Compilation Kubeflow : réussie.
- PostgreSQL, MLflow et Kubeflow : disponibles.
- Alias du Model Registry : inchangés.
- Aucun déploiement staging ou production effectué.

Le développement individuel est validé.
L'intégration commune reste soumise à la revue du binôme.

## Acceptation commune

Décision acceptée le 31 décembre 2026. Revue GitHub : PR #33 et PR #42.
