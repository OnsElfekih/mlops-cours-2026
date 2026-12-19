# HPO Optuna et Kubeflow

Les essais d'optimisation utilisent uniquement le train, avec validation croisée
stratifiée. Le test est réservé à l'évaluation distincte. Le budget, les plis,
le parallélisme et l'espace de recherche sont définis dans params.yaml (hpo).
Le seed de l'algorithme de recherche reste distinct du seed du modèle et des plis
(cfg.random_state). L'ordre des essais TPE en parallèle dépend de leur achèvement.

## Résultats historiques (sorties du 19 décembre 2026)

| Étude PostgreSQL | Total | COMPLETE | PRUNED | FAIL | Meilleur ROC-AUC CV COMPLETE |
|---|---:|---:|---:|---:|---:|
| german-credit-hpo | 20 | 11 | 9 | 0 | 0.7776464838134668 |
| german-credit-hpo-kfp-v1 | 20 | 15 | 5 | 0 | 0.7770036704809001 |

Les deux meilleurs essais portent le numéro 14, mais appartiennent à deux
études différentes. La première étude contient les tests KFP successifs,
la seconde correspond au workflow complet. Le modèle v15, alias optuna-candidate,
provient de la première (C=0.048164079340684084, class_weight=null).
Run d'évaluation bb00067b2f2646989d6fae189f1bb26a, ROC-AUC test 0.8075.
Au seuil de référence 0.3182, coût 104 contre 108 pour le baseline, rappel
0.7833 contre 0.8833. Au seuil théorique de coût, coût 131. Ces observations
ne prouvent ni une amélioration de ROC-AUC ni la supériorité du modèle.
Le test ayant déjà été consulté, la comparaison est exploratoire.
Le champion v13 et le challenger v14 restent inchangés.

## Corrections et validation hors cluster

```bash
uv run python -m py_compile hpo/*.py
uv run pytest -q tests/test_hpo_config.py tests/test_hpo_objective.py
uv run python -m hpo.kfp_pipeline
```

La compilation génère le manifeste mais ne soumet aucun workflow. Le YAML
historique reste intact tant que cette commande n'est pas exécutée.

Le pipeline mis à jour utilise une nouvelle étude par exécution, identifiée
par le run parent MLflow. Les workers vérifient le protocole et refusent les
identifiants déjà enregistrés. Le nombre de workers est fixé à la compilation.
Ne pas lancer plusieurs pods avec le même identifiant : le contrôle de doublon
est un contrôle applicatif, pas un verrou transactionnel PostgreSQL.
Le parent FINISHED indique que l'initialisation est faite ; le tag hpo_phase
complete et le statut du workflow valident le résultat agrégé.
Le pipeline demande la nouvelle image HPO 1.0.6 qui doit être construite
et poussée avant toute exécution future. Ne pas soumettre de run lors de l'audit.

## Consultation et évaluation

La CLI hpo.evaluate sans --evaluate consulte l'étude existante et affiche
le meilleur essai COMPLETE et les états. Utiliser l'environnement PostgreSQL
du cluster (Secret et POSTGRES_HOST, pilote psycopg) pour les études distantes,
ou la configuration SQLite pour les études locales.

L'option --evaluate, non utilisée pendant l'audit, exige le nom d'étude,
le run baseline et la politique de seuil. Une étude ancienne sans empreinte
requiert un consentement explicite --allow-legacy. Aucun alias n'est modifié
par cette commande. En particulier, une étude historique ne doit pas être
réétiquetée avec un protocole qu'elle n'a pas enregistré.

Les coûts des essais élagués sont désormais nommés cv_partial_business_cost.
Les essais historiques ne sont pas modifiés ou reclassés rétroactivement.
Le dernier pli terminé signifie que l'essai est complet.

## Analyse des résultats historiques

Les fichiers CSV et JSON permettent de reproduire
les graphiques sans relancer la recherche Optuna.

    uv run python -m hpo.report

La comparaison historique avec le socle utilise
hpo.compare et deux identifiants de runs MLflow.

Les graphiques et rapports sont enregistrés dans
le dossier hpo_audit du run MLflow suivant :

    50a54e9dadd24caab1639504976b4a69

Résultats des contrôles :

- Ruff : aucune erreur.
- Tests unitaires HPO : 11/11.
- Image scoring-hpo:1.0.6 : publiée dans le registre local.
- Études PostgreSQL : 40 essais conservés.
- Traçabilité MLflow : 20 runs enfants vérifiés.
- Rapports MLflow : 11 artefacts vérifiés.

Le champion v13, le challenger v14 et
le candidat Optuna v15 restent inchangés.

La nouvelle version du pipeline compile.
Son exécution de bout en bout reste à valider.
