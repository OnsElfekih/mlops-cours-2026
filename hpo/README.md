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

La version 1.0.6 a été validée de bout en bout le 20 décembre 2026.


## Validation finale du 20 décembre 2026

### Architecture

- Optuna TPESampler et MedianPruner.
- Validation croisée stratifiée à 3 plis.
- Budget de 20 essais.
- Maximum de 3 workers Kubernetes en parallèle.
- Études persistées dans PostgreSQL.
- Suivi des runs parents et enfants dans MLflow.
- Identifiant unique et empreinte du protocole par étude.
- Synthèse automatique du meilleur essai dans Kubeflow.

### Résultats des études PostgreSQL

| Étude | COMPLETE | PRUNED | FAIL | ROC-AUC CV |
|---|---:|---:|---:|---:|
| german-credit-hpo | 11 | 9 | 0 | 0.777646 |
| german-credit-hpo-kfp-v1 | 15 | 5 | 0 | 0.777004 |
| HPO 1.0.6 | 16 | 4 | 0 | 0.777154 |

Total : 60 essais persistés, dont 42 COMPLETE et 18 PRUNED.

Le workflow hpo-parallel-5rmjd a terminé avec succès.
La nouvelle étude contient exactement 20 essais et
les 20 identifiants de workers attendus.

Étude finale :

    german-credit-hpo-kfp-v1-b2802f1b189e4163aea1edd394cdfa8c

Meilleur essai : 13.
C = 0.046747047229191346, class_weight = balanced.

Run parent MLflow :

    b2802f1b189e4163aea1edd394cdfa8c

Run d'évaluation :

    40f9eda35f494ef4bc68f7edcdf8c894

Logged Model :

    m-798161d8a6c646a89342a5bd2598a992

Le modèle est READY, sans modification du Model Registry.

### Benchmark contrôlé

Les deux méthodes utilisent le même dataset
d'entraînement, le même estimateur, les mêmes plis,
un seed de 42 et un budget de 20 essais.

Exécution séquentielle avec un thread par méthode.

| Indicateur | Grid Search | Optuna |
|---|---:|---:|
| Essais | 20 | 20 |
| COMPLETE | 20 | 11 |
| PRUNED | 0 | 9 |
| Folds calculés | 60 | 51 |
| Temps en secondes | 1.729003 | 1.370333 |
| ROC-AUC CV | 0.777758491 | 0.777757413 |
| Coût métier CV | 149 | 147.333333 |

Optuna évite 9 entraînements, soit 15 % des folds,
avec une performance CV presque identique.

Le gain de temps observé est de 20.74 %.
Il s'agit d'une mesure unique, non d'une garantie
de gain reproductible sur d'autres exécutions.

Run MLflow du benchmark :

    e3a822ecd6a940d8984693954f4e15b2

Prévisualisation du protocole sans entraînement :

    uv run python -m hpo.benchmark

Exécution explicite de nouvelles expériences :

    uv run python -m hpo.benchmark --execute

Ce benchmark crée des études en mémoire et conserve
les résultats dans un nouveau dossier.
Il ne modifie pas les études PostgreSQL historiques.

### Gouvernance et traçabilité

La gate du Lab 6 exige une ROC-AUC minimale de 0.70
et un coût métier inférieur ou égal à celui du champion.

Résultats recalculés sur le dataset de test actuel :

| Modèle | ROC-AUC | F1 | Recall | Accuracy | Coût |
|---|---:|---:|---:|---:|---:|
| Champion v13 | 0.802619 | 0.587571 | 0.866667 | 0.635 | 105 |
| Optuna v15 | 0.807500 | 0.643836 | 0.783333 | 0.740 | 104 |
| Optuna 1.0.6 | 0.808929 | 0.538071 | 0.883333 | 0.545 | 119 |

Le candidat v15 satisfait la gate de performance.
Le modèle 1.0.6 échoue sur le coût métier.

L'analyse d'équité réutilise le code du Lab 8
au commit 8146f3f, sans merge de branches.

Les trois modèles présentent des ratios d'acceptation
inférieurs à 0.8 pour les attributs examinés.
Certains groupes ont moins de 30 observations.
Une revue reste nécessaire.

Le champion v13 possède des métriques historiques
différentes des métriques recalculées sur le test actuel.
Les empreintes historiques concernent les données brutes.
L'origine exacte de l'écart n'est pas établie.

Les résultats sur le test restent exploratoires.
Aucune équité complète ni aptitude au déploiement
réel n'est affirmée.

L'audit ne déclenche aucune promotion automatique.

Alias conservés :

- champion : 13
- challenger : 14
- optuna-candidate : 15

Run MLflow de gouvernance :

    696847b1e6a642ab96d57ea38cdd65b4

### Rapports

- reports/hpo/v106/
- reports/hpo/benchmark/20261220-120527-d618c4d5/
- reports/hpo/governance/

### Accès aux artefacts MLflow

Si le client local ne peut pas télécharger les
artefacts via les URL présignées internes :

    export MLFLOW_ENABLE_PROXY_MULTIPART_DOWNLOAD=false

Ce réglage a permis de charger les trois modèles
sans modifier le serveur MLflow.

### Périmètre de livraison

Le développement est conservé sur ext/hpo.

La version v15 a été validée en ONNX et dans Docker.
Le déploiement KServe du candidat n'a pas été effectué.

La promotion réelle et l'intégration dans les branches
partagées restent soumises à la revue du binôme.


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
