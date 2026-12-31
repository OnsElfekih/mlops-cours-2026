# Credit Scoring MLOps — Ons Elfekih & Eya Guizani

Plateforme MLOps de scoring bancaire permettant d'estimer le risque
de crédit, de déployer un modèle versionné et de surveiller ses
performances, sa sécurité et son équité.

## Organisation du binôme

Option A — Dépôt commun.

https://github.com/OnsElfekih/mlops-cours-2026

Le socle est développé en binôme. Chaque membre réalise une extension
personnelle sur une branche dédiée, relue par son partenaire avant
fusion dans main.

## Projet en ligne

| Élément | Information |
|---|---|
| URL | https://scoring-api-505615962031.europe-west1.run.app |
| Documentation API | [Swagger](https://scoring-api-505615962031.europe-west1.run.app/docs) |
| Fournisseur | Google Cloud Platform |
| Service | Cloud Run |
| Région | europe-west1 |
| Version API | 2.1.27 |
| Modèle | scoring-model@champion v13 |
| Seuil de décision | 0.3182 |

### Déploiement Cloud Run

Depuis Cloud Shell ou un poste disposant de gcloud :

```bash
gcloud services enable run.googleapis.com

gcloud run deploy scoring-api \
  --image ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.27 \
  --region europe-west1 \
  --port 8000 \
  --allow-unauthenticated \
  --cpu 1 \
  --memory 512Mi \
  --min-instances 0 \
  --max-instances 2 \
  --set-env-vars LOG_PREDICTIONS=false
```

Configurer la sonde de démarrage sur le port 8000.

Pour mettre à jour le modèle, exporter le champion en ONNX,
fusionner les modifications dans main, puis déployer le nouveau
tag publié par la CI.

Le service utilise au maximum deux instances, avec une alerte
de budget de 10 dollars par mois.

La journalisation des prédictions est désactivée sur Cloud Run.
La stack de monitoring est exécutée sur le cluster Kubernetes local.

## Démarrage rapide

Prérequis : Docker, kind, kubectl, Helm, uv, Git et 16 Go de RAM.

```bash
git clone git@github.com:OnsElfekih/mlops-cours-2026.git
cd mlops-cours-2026
cp .env.example .env
make up && make pf
uv sync
```

Configurer les identifiants du stockage DVC dans la configuration
locale conformément au [Lab 1](labs/m1-versioning/README.md),
section 10.4, avant toute opération sur le remote.

Sur le même cluster, si le remote contient déjà les artefacts :

```bash
uv run dvc pull
uv run dvc repro
```

Sur un nouveau cluster avec un remote vide :

```bash
uv run dvc repro
uv run dvc push
```

Ne pas versionner les identifiants ni les modifications locales
de dvc.lock produites lors de la reconstruction sur un autre poste.

Pour installer les composants complémentaires et reproduire
le pipeline et le déploiement Kubernetes :

- [Pipeline Kubeflow et Airflow](labs/m2-pipelines/README.md)
- [Validation des données et du modèle](labs/m3-validation/README.md)
- [Packaging ONNX et API](labs/m4-packaging/README.md)
- [Déploiement KServe](labs/m5-serving/README.md)
- [CI/CD et GitOps](labs/m6-cicd/README.md)
- [Monitoring](labs/m7-monitoring/README.md)
- [Gouvernance](labs/m8-governance/README.md)

### Exemple de prédiction

```bash
URL=https://scoring-api-505615962031.europe-west1.run.app

curl -fsS "$URL/health"
curl -fsS "$URL/metadata"

uv run python packaging/sample_request.py > /tmp/request.json

curl -fsS -X POST "$URL/predict" \
  -H "Content-Type: application/json" \
  -d @/tmp/request.json
```

## Cas d'usage

Le projet traite un problème de classification binaire du risque
de crédit bancaire.

Le modèle estime la probabilité qu'un dossier appartienne à la
classe bad afin d'aider à identifier les emprunteurs présentant
un risque de défaut.

La décision tient compte du coût métier :

- Faux négatif : 5 unités de coût.
- Faux positif : 1 unité de coût.

Le système constitue un prototype pédagogique d'aide à la décision.
Il ne remplace pas l'évaluation humaine d'un dossier de crédit.

## Données

Le projet utilise German Credit.

| Caractéristique | Valeur |
|---|---:|
| Observations | 1000 |
| Variables explicatives | 20 |
| Variables numériques | 7 |
| Variables catégorielles | 13 |
| Classe good | 700 |
| Classe bad | 300 |
| Jeu d'entraînement | 800 |
| Jeu de test | 200 |

Le contrat dataset.yaml centralise la cible, les variables,
les attributs sensibles et les coûts métier.

Les données sont versionnées avec DVC et stockées dans SeaweedFS.

Le dataset présente des limites liées à son ancienneté,
à sa représentativité et aux attributs sensibles.

Voir la [Dataset Card](docs/dataset-card.md).

## Architecture

```mermaid
flowchart TD
    A[German Credit] --> B[DVC et SeaweedFS]
    B --> C[Validation Great Expectations]
    C --> D[Pipeline Kubeflow]
    D --> E[Entraînement et évaluation]
    E --> F[Gate de validation]
    F --> G[MLflow Model Registry]
    G --> H[Export ONNX]
    H --> I[API FastAPI et Docker]
    I --> J[GitHub Actions et GHCR]
    J --> K[Argo CD et KServe]
    J --> L[Google Cloud Run]
    K --> M[Prometheus et Loki]
    M --> N[Grafana et Evidently]
    N --> O[Alertmanager]
    O --> P[Webhook Continuous Training]
    P --> D
    D --> Q[Optuna HPO]
    Q --> E
    M --> R[Drift des prédictions]
    R --> O
```

### Composants

| Couche | Technologies |
|---|---|
| Versioning | Git, DVC, SeaweedFS |
| Expérimentation | MLflow |
| Orchestration | Kubeflow Pipelines, Airflow |
| Validation | Great Expectations, Evidently |
| Modélisation | Scikit-learn |
| Packaging | ONNX, FastAPI, Docker |
| Serving | Kubernetes, KServe |
| CI/CD/CT | GitHub Actions, Argo CD |
| Observabilité | Prometheus, Grafana, Loki, Alertmanager |
| Gouvernance | Trivy, ModelScan, Fairlearn, SHAP, ESO, RBAC |
| Cloud | Google Cloud Run |
| Extensions | Optuna, drift des prédictions |

Les décisions d'architecture sont documentées dans
[docs/adr/](docs/adr/).

## Modèle et résultats

Le champion déployé repose sur une régression logistique
avec pondération des classes.

### Configuration du champion

| Paramètre | Valeur |
|---|---:|
| Modèle | Logistic Regression |
| Version déployée | v13 |
| C | 0.1 |
| Class weight | balanced |
| Random state | 42 |
| Seuil de décision | 0.3182 |
| Taille du jeu de test | 200 |

### Performances enregistrées dans MLflow

| Métrique | Résultat |
|---|---:|
| ROC-AUC | 0.8094 |
| Average Precision | 0.6463 |
| Accuracy | 0.6000 |
| F1-score | 0.5699 |
| Precision | 0.4206 |
| Recall | 0.8833 |
| Coût métier | 108 |
| Coût moyen par dossier | 0.540 |

### Matrice de confusion

| Classe réelle | Prédit good | Prédit bad |
|---|---:|---:|
| good | 67 | 73 |
| bad | 7 | 53 |

Le modèle détecte 53 dossiers à risque sur 60.
Le seuil privilégie la détection des dossiers à risque
en tenant compte du coût des faux négatifs.

Le coût métier est calculé selon :

- FN = 5
- FP = 1
- Coût total = 7 x 5 + 73 x 1 = 108

Run MLflow :
`41645c9d37064912b1ac81334bce04f1`.

Les métriques ont été vérifiées directement dans MLflow
le 31 décembre 2026 et correspondent à reports/metrics.json.

Les résultats historiques des comparaisons HPO et des
expérimentations individuelles sont conservés séparément.

Voir la [Model Card](model-card/model-card.md).

### Performance du packaging ONNX

Benchmark historique réalisé sur le modèle v12,
avec 1000 appels par backend après 10 appels de chauffe.

| Backend | P50 (ms) | P95 (ms) | P99 (ms) |
|---|---:|---:|---:|
| Scikit-learn | 3.451 | 4.048 | 4.996 |
| ONNX Python | 0.077 | 0.092 | 0.125 |
| ONNX batch 100 | 0.298 | 0.379 | 0.535 |

L'export ONNX réduit la latence médiane d'inférence
d'un facteur 44.7 pour une prédiction individuelle.

Ce benchmark ne mesure pas la latence réseau
ni le temps de réponse HTTP de Cloud Run.

Source : [Benchmark ONNX](reports/benchmark.md).

### Validation du socle

| Lab | Domaine | Contrôles réussis |
|---|---|---:|
| 0 | Installation | 19/19 |
| 1 | Versioning | 18/18 |
| 2 | Pipelines | 19/19 |
| 3 | Validation | 20/20 |
| 4 | Packaging | 16/16 |
| 5 | Serving | 14/14 |
| 6 | CI/CD/CT | 18/18 |
| 7 | Monitoring | 15/15 |
| 8 | Gouvernance | 29/29 |
| Total | Socle obligatoire | 168/168 |

Résultats de la campagne de validation du 31 décembre 2026.

### Monitoring

- 5979 prédictions générées en 300 secondes.
- Aucune erreur API pendant le test.
- 5000 prédictions analysées par Evidently.
- 0 variable en dérive sur 20 en trafic normal.
- Seuil PSI : 0.25.

### Consolidation du Lab 7

Les deux membres ont réalisé et validé le Lab 7
sur leurs environnements respectifs.

| Indicateur historique | Ons | Eya |
|---|---:|---:|
| Validation personnelle | 15/15 | 15/15 |
| Champion conservé | v13 | v14 |
| ROC-AUC | 0.8026 | 0.8094 |
| Captures | 7 | 10 |
| Fichiers d'analyse canary | 8 | 8 |

Les versions proviennent de deux registres MLflow distincts.
Ces résultats ne constituent pas une comparaison contrôlée
des performances des modèles.

#### Contributions retenues

| Composant | Contribution retenue |
|---|---|
| Instrumentation API | Commune |
| Dashboard Grafana | Commune |
| Détection du drift | Commune |
| Alertes Prometheus et Alertmanager | Commune |
| Dockerfile et Dockerignore Evidently | Eya |
| Documentation des dépendances Evidently | Eya |
| PodMonitor | Eya |
| Kustomization Grafana | Eya |
| Ressources Grafana | Ons |
| Script de validation | Ons |
| Overlays GitOps | Ons |
| Rapports et captures | Ons et Eya |

#### Validation de la solution consolidée

Campagne du 18 décembre 2026.

| Contrôle | Résultat |
|---|---:|
| Tests monitoring | 13/13 |
| Tests unitaires | 50/50 |
| Liens documentaires | 39/39 |
| Requêtes en trafic normal | 1199 |
| Erreurs API | 0 |
| Variables en dérive | 0/20 |
| PSI maximal | 0.117 |
| Validation Lab 7 | 15/15 |
| Requêtes staging | 234 |
| Erreurs staging | 0 |
| Redémarrages du pod staging | 0 |

Les expérimentations des deux membres sont conservées
dans le dépôt.

Sources :

- [Rapport Ons](reports/rapport-m7.md)
- [Rapport Eya](reports/rapport-m7-eya.md)
- [Rapport de consolidation](reports/rapport-m7-consolidation.md)
- [PR Ons #29](https://github.com/OnsElfekih/mlops-cours-2026/pull/29)
- [PR Eya #26](https://github.com/OnsElfekih/mlops-cours-2026/pull/26)
- [PR Eya #30](https://github.com/OnsElfekih/mlops-cours-2026/pull/30)
- [PR de consolidation #32](https://github.com/OnsElfekih/mlops-cours-2026/pull/32)

### Sécurité et gouvernance

- Réduction des CVE HIGH/CRITICAL de 63 à 19.
- Réduction relative de 69.84 %.
- Image Distroless sans shell et exécutée en non-root.
- Audit ModelScan du modèle ONNX.
- Analyse d'équité avec Fairlearn.
- Explications globales et locales avec SHAP.
- Gestion des secrets avec External Secrets Operator.
- Contrôle des permissions Kubernetes avec RBAC.

Les vulnérabilités restantes et les limites d'équité
sont documentées dans les rapports de gouvernance.

## Extensions

### Ons Elfekih — Optimisation des hyperparamètres

Branche : ext/hpo.

Niveau : 2/3.

Optuna optimise les hyperparamètres de la régression logistique.
Kubeflow orchestre les essais et MLflow assure leur traçabilité.

Résultats :

- 20 essais distribués.
- 16 essais terminés et 4 arrêts anticipés.
- Trois tâches simultanées au maximum.
- Meilleure ROC-AUC en validation croisée : 0.777154.
- 15 % d'entraînements évités lors du benchmark séquentiel.
- Réduction du temps de calcul de 20.74 % sur une mesure.
- 15 tests HPO réussis.

Le candidat distribué obtient une ROC-AUC de 0.8089,
mais son coût métier augmente de 105 à 119.
La promotion est bloquée par la gate de validation.

Le champion v13 reste en production.

Documentation :

- [Pull request #33](https://github.com/OnsElfekih/mlops-cours-2026/pull/33)
- [Rapport HPO](docs/rapport-hpo.md)
- [ADR Optuna](docs/adr/0001-optuna-hpo-distribue.md)
- [Résultats HPO](reports/hpo/)

### Eya Guizani — Drift des prédictions

Branche : ext/drift-predictions.

Niveau : 3/3.

L'extension surveille la distribution des scores,
les taux de refus et les performances lorsque la vérité
terrain devient disponible.

Résultats documentés dans la démonstration de l'extension :

- 600 demandes de test.
- 11/11 vérifications réussies.
- 16 tests automatisés.
- PSI des scores en trafic normal : 0.015.
- PSI en scénario de dérive : 0.46.
- ROC-AUC après dégradation simulée : 0.647.

La dérive des scores déclenche un avertissement.
La dégradation confirmée par les labels peut déclencher
le réentraînement.

Documentation :

- [Pull request #35](https://github.com/OnsElfekih/mlops-cours-2026/pull/35)
- [Rapport de l'extension](docs/extension-drift-predictions.md)
- [ADR drift](docs/adr/0002-surveiller-les-predictions-avant-la-verite-terrain.md)

## Démo

L'API est accessible depuis Swagger :

https://scoring-api-505615962031.europe-west1.run.app/docs

1. Vérifier GET /health.
2. Consulter GET /metadata.
3. Exécuter POST /predict avec un dossier de crédit.
4. Observer le score et la décision retournés.

La démonstration Kubernetes présente également le pipeline,
MLflow, Argo CD, Grafana et les deux extensions.

## Équipe

| Membre | GitHub | Extension |
|---|---|---|
| Ons Elfekih | [OnsElfekih](https://github.com/OnsElfekih) | HPO Optuna |
| Eya Guizani | [Eya0519](https://github.com/Eya0519) | Drift des prédictions |

Projet réalisé dans le cadre du cours MLOps 2026 à IT Business School.

## Répartition des contributions

### Organisation du travail

Chaque membre développe et valide ses contributions sur des branches
dédiées. Les travaux sont ensuite comparés, relus et intégrés dans
le dépôt commun.

Les branches d'intégration permettent de consolider les contributions
avant leur fusion dans main.

### Contributions au socle

| Module | Domaine | Preuves GitHub |
|---|---|---|
| Lab 0 | Installation et infrastructure | [Ons #3](https://github.com/OnsElfekih/mlops-cours-2026/pull/3), [Eya #6](https://github.com/OnsElfekih/mlops-cours-2026/pull/6) |
| Lab 1 | Versioning des données et modèles | [Ons #8](https://github.com/OnsElfekih/mlops-cours-2026/pull/8) |
| Lab 2 | Orchestration des pipelines | [Ons #5](https://github.com/OnsElfekih/mlops-cours-2026/pull/5), [Améliorations #12](https://github.com/OnsElfekih/mlops-cours-2026/pull/12) |
| Lab 3 | Validation des données et modèles | [Ons #11](https://github.com/OnsElfekih/mlops-cours-2026/pull/11), [Eya #13](https://github.com/OnsElfekih/mlops-cours-2026/pull/13), [Consolidation #14](https://github.com/OnsElfekih/mlops-cours-2026/pull/14) |
| Lab 4 | Packaging et conteneurisation | [Eya #15](https://github.com/OnsElfekih/mlops-cours-2026/pull/15), [Consolidation #16](https://github.com/OnsElfekih/mlops-cours-2026/pull/16) |
| Lab 5 | Serving et autoscaling | [Ons #18](https://github.com/OnsElfekih/mlops-cours-2026/pull/18), [Consolidation #19](https://github.com/OnsElfekih/mlops-cours-2026/pull/19), [Intégration #20](https://github.com/OnsElfekih/mlops-cours-2026/pull/20) |
| Lab 6 | CI/CD et Continuous Training | [Ons #21](https://github.com/OnsElfekih/mlops-cours-2026/pull/21), [Intégration du rapport Eya par Ons #23](https://github.com/OnsElfekih/mlops-cours-2026/pull/23), [Consolidation #24](https://github.com/OnsElfekih/mlops-cours-2026/pull/24) |
| Lab 7 | Monitoring et observabilité | [Ons #29](https://github.com/OnsElfekih/mlops-cours-2026/pull/29), [Consolidation #32](https://github.com/OnsElfekih/mlops-cours-2026/pull/32) |
| Lab 8 | Gouvernance et sécurité | [Consolidation #38](https://github.com/OnsElfekih/mlops-cours-2026/pull/38) |
| Lab 9 | LLMOps et RAG | [Ons #37](https://github.com/OnsElfekih/mlops-cours-2026/pull/37), [Eya #39](https://github.com/OnsElfekih/mlops-cours-2026/pull/39), [Consolidation #40](https://github.com/OnsElfekih/mlops-cours-2026/pull/40) |

Ce tableau référence les pull requests fusionnées identifiées dans
l'historique. Il ne constitue pas une liste exhaustive des contributions
individuelles. Les commits, rapports et entrées du journal complètent
la traçabilité du travail.

### Responsabilités individuelles

| Travail | Responsable | Preuve |
|---|---|---|
| Extension HPO distribuée | Ons Elfekih | [PR #33](https://github.com/OnsElfekih/mlops-cours-2026/pull/33) |
| Extension drift des prédictions | Eya Guizani | [PR #35](https://github.com/OnsElfekih/mlops-cours-2026/pull/35) |
| Déploiement Google Cloud Run | Eya Guizani | [PR #41](https://github.com/OnsElfekih/mlops-cours-2026/pull/41) |
| Campagne de revalidation locale du socle | Ons Elfekih | Contrôles du 31 décembre 2026 |
| Consolidation du socle | Ons et Eya | Historique des PR et rapports |
| Relecture des extensions | Ons et Eya | Approbations des PR #33 et #35 |

### Traçabilité des contributions

- [Historique des commits](https://github.com/OnsElfekih/mlops-cours-2026/commits/main/)
- [Pull requests fusionnées](https://github.com/OnsElfekih/mlops-cours-2026/pulls?q=is%3Apr+is%3Amerged)
- [Journal de bord](docs/journal.md)
- [Rapports techniques](reports/)
- [Décisions d'architecture](docs/adr/)

## Travaux complémentaires — Lab 9 LLMOps

En complément du socle obligatoire, les deux membres ont
réalisé un système RAG évalué et observé.

Les contributions ont été intégrées dans le dépôt commun
via la PR #40.

### Architecture RAG

- Ollama : modèle qwen3.5:4b.
- Qdrant : indexation et recherche vectorielle.
- API RAG : génération de réponses avec sources.
- Ragas : évaluation de la qualité des réponses.
- Phoenix : traçabilité des chaînes, retrievers et LLM.
- Prometheus : suivi de la consommation de tokens.
- Protection contre les injections de prompts.

### Résultats des expérimentations individuelles

| Indicateur | Ons | Eya |
|---|---:|---:|
| Documents indexés | 11 | 11 |
| Chunks indexés | 1454 | 1454 |
| Questions du golden set | 28 | 28 |
| Questions évaluées avec Ragas | 5 | 5 |
| Faithfulness | 0.971 | 0.921 |
| Answer Relevancy | 0.686 | 0.668 |
| Context Precision | 0.698 | 0.681 |
| Context Recall | 0.833 | 0.800 |
| Attaques bloquées après protection | 3 | 3 |
| Requête légitime acceptée | Oui | Oui |
| Validation Lab 9 | 17/17 | 17/17 |

Les deux réalisations dépassent le seuil de faithfulness
de 0.7 exigé par le Lab 9.

Les résultats d'Ons sont supérieurs sur les quatre métriques
Ragas mesurées. Toutefois, l'évaluation porte sur seulement
cinq questions et ne permet pas de conclure à une
supériorité générale.

### Observabilité et sécurité

Les deux réalisations valident :

- Les traces CHAIN, RETRIEVER et LLM dans Phoenix.
- Le comptage des tokens consommés.
- L'exposition des métriques de l'API RAG.
- La restitution des sources documentaires.
- Le blocage de trois attaques après protection.
- Le passage d'une requête légitime.

### Preuves et reproductibilité

| Livrable | Ons | Eya |
|---|---|---|
| Résultats Ragas | [JSON](rag/reports/ragas_summary.json) | [JSON](rag/eya/reports/ragas_summary.json) |
| Résultats détaillés | [CSV](rag/reports/ragas_results.csv) | [CSV](rag/eya/reports/ragas_results.csv) |
| Validation | [17/17](rag/reports/check_m9.log) | [17/17](rag/eya/reports/check_m9.log) |
| Pull request | [#37](https://github.com/OnsElfekih/mlops-cours-2026/pull/37) | [#39](https://github.com/OnsElfekih/mlops-cours-2026/pull/39) |

- [PR de consolidation #40](https://github.com/OnsElfekih/mlops-cours-2026/pull/40)
- [Code RAG](rag/)
- [Documentation du Lab 9](labs/m9-llmops/README.md)

Commande de validation :

```bash
make check-m9
```

Le module RAG reste indépendant du service de scoring
bancaire déployé sur Cloud Run.

## Bilan du projet

Le projet couvre le cycle de vie du Machine Learning, depuis
le versioning des données jusqu'au déploiement et à la surveillance
du modèle.

| Dimension | Résultat |
|---|---|
| Socle obligatoire | Labs 0 à 8 validés sur le cluster d'Ons |
| Contrôles du socle | 168/168 |
| Module complémentaire | Lab 9 : Ons 17/17, Eya 17/17 |
| Extensions individuelles | 2 extensions fusionnées et relues |
| Optimisation HPO | 15 % d'entraînements évités lors du benchmark |
| Monitoring | 5979 requêtes sans erreur pendant le test local |
| Sécurité | Réduction des CVE HIGH/CRITICAL de 63 à 19 |
| Gouvernance | 29/29 contrôles réussis |
| Déploiement cloud | API HTTPS accessible |
| Reproductibilité | Git, DVC, MLflow et pipelines versionnés |

### Limites et perspectives

- German Credit contient seulement 1000 observations historiques.
- Les résultats ne garantissent pas une généralisation à une
  population bancaire actuelle.
- Le candidat HPO distribué n'a pas remplacé le champion,
  car son coût métier dépasse celui du modèle de référence.
- Les labels de l'extension drift des prédictions sont simulés.
- Les 19 CVE HIGH/CRITICAL restantes nécessitent un suivi.
- Les contrôles de gouvernance ne constituent pas une certification
  réglementaire.
- Le monitoring Kubernetes local n'est pas déployé intégralement
  sur Cloud Run.

## Livrables

- [Dataset Card](docs/dataset-card.md)
- [Model Card](model-card/model-card.md)
- [Journal de bord](docs/journal.md)
- [Décisions d'architecture](docs/adr/)
- [Rapports des labs](reports/)
- [Rapport HPO](docs/rapport-hpo.md)
- [Rapport drift des prédictions](docs/extension-drift-predictions.md)

Le rapport technique PDF, le poster et les QR codes
seront ajoutés avant le tag final.

## Validation

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -q

make check-m10 JALON=j2
```

Pré-contrôle documentaire sans cluster :

```bash
./labs/m10-capstone/check.sh --jalon j2 --sans-cluster --gh
```

Les énoncés du cours restent disponibles dans
[labs/README.md](labs/README.md).
