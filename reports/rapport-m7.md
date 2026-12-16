# Rapport — Lab 7 : monitoring du modèle de scoring

Auteure : Ons El Fekih
Date : 16/12/2026
Branche : Ons/m7-monitoring
Dataset : German Credit

## 1. Architecture déployée

Le système surveille le modèle de scoring servi par KServe
et déployé sur Kubernetes avec Argo CD.

### Architecture

```
Traffic Generator
        |
        v
KServe / API FastAPI instrumentée
        |
        +--> PodMonitor --> Prometheus --> Grafana
        |                       |
        |                       v
        |                  Alertmanager --> Slack (webhook de test)
        |
        +--> Logs JSON --> Alloy --> Loki
                                      |
                                      v
                              CronJob Evidently
                                |     |     |
                                |     |     +--> S3 : rapports HTML
                                |     |
                                |     +--> Pushgateway --> Prometheus
                                |
                       Calcul local du drift
                                |
                                v
                          Webhook CT
                                |
                                v
                       Kubeflow Pipelines
                                |
                                v
                         MLflow Registry
                                |
                          Quality Gate
                                |
                   Si promotion acceptée
                                |
                                v
                   GitOps --> Argo CD --> KServe
```

### Composants

| Composant | Rôle |
|---|---|
| KServe | Serving du modèle et répartition du trafic |
| Argo CD | Synchronisation des déploiements avec Git |
| PodMonitor | Collecte des métriques par révision |
| Prometheus | Stockage et interrogation des métriques |
| Grafana | Visualisation des indicateurs |
| Alloy | Collecte des journaux Kubernetes |
| Loki | Centralisation des journaux |
| Evidently | Détection du drift |
| Pushgateway | Publication des métriques du CronJob |
| Alertmanager | Gestion et routage des alertes |
| Kubeflow | Réentraînement du modèle |
| MLflow | Traçabilité et gestion des versions |
| SeaweedFS S3 | Stockage des données et rapports |

Le CronJob Evidently s'exécute toutes les 15 minutes.
Il compare les données de référence DVC aux demandes
récentes collectées dans Loki.

Le webhook CT fonctionne sur le poste local.
Pour la démonstration, le calcul Evidently est relancé
localement afin de lui transmettre un événement de drift.

Les opérations GitOps du Lab 7 ciblent exclusivement
la branche lab/m7-monitoring.

## 2. Instrumentation et dashboard

### Métriques exposées par l'API

| Métrique | Type | Labels applicatifs | Utilité |
|---|---|---|---|
| ml_predictions_total | Counter | model, version, outcome | Nombre et taux de décisions |
| ml_inference_latency_seconds | Histogram | Aucun | Latence P95 et P99 |
| ml_prediction_score | Histogram | Aucun | Distribution des scores |
| ml_predictions_by_group_total | Counter | attribute, group, outcome | Décisions par groupe |
| http_requests_total | Counter | method, handler, code | Trafic et erreurs HTTP |
| ml_model_info | Info | api_version, model, model_version, threshold | Identification du modèle servi |

Le PodMonitor ajoute notamment les labels namespace,
isvc et revision pour distinguer les révisions KServe.

### Trafic normal

Le générateur envoie environ 20 requêtes par seconde.

- Latence P95 : environ 4,8 ms.
- Latence P99 : environ 5 ms.
- Taux de succès observé : 100 %.
- Taux de refus : environ 58 %.
- Modèle servi : version 13.
- Seuil de décision : 0,3182.
- Drift de référence : 0 %.

![Dashboard Grafana en trafic normal](m7/screenshots/grafana-normal.png)

### Trafic dérivé

Une dérive est injectée sur age et credit_amount.

Le taux de refus observé atteint environ 67,6 %.
Le job Evidently identifie deux variables en dérive
sur les vingt variables du modèle.

![Dashboard Grafana pendant le drift](m7/screenshots/grafana-drift.png)

### Journalisation

Alloy collecte les journaux JSON des prédictions
et les transmet à Loki.

Les journaux permettent de filtrer les décisions,
d'analyser le trafic et de distinguer les révisions.

Exemples de requêtes LogQL :

```logql
{namespace="scoring", container="kserve-container"}
```

```logql
{namespace="scoring", container="kserve-container"}
|= `"event":"prediction"` | json | prediction = "1"
```

## 3. Alertes

Huit règles d'enregistrement et six règles d'alerte
sont configurées dans monitoring/scoring-alerts.yaml.

| Alerte | Condition | Durée | Sévérité | Runbook |
|---|---|---|---|---|
| ScoringHighLatency | P95 sur 5 min > 0,2 s | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringhighlatency) |
| ScoringErrorBudgetBurn | Burn rate 14,4x sur 1h et 5min, ou 6x sur 6h et 30min | 2 min | critical | [Runbook](../monitoring/runbooks.md#scoringerrorbudgetburn) |
| ScoringDataDrift | ml_drift_detected == 1, associé à ml_drift_share | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringdatadrift) |
| ScoringPositiveRateShift | Écart absolu entre taux positifs 5min et 6h > 0,10, avec RPS > 0,1 | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringpositiverateshift) |
| ScoringNoReplicaAvailable | Nombre de replicas disponibles < 1 | 2 min | critical | [Runbook](../monitoring/runbooks.md#scoringnoreplicaavailable) |
| ScoringDriftJobStale | time() - max(push_time_seconds{job="scoring-drift"}) > 2700 | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringdriftjobstale) |

Les expressions PromQL complètes sont disponibles dans
[scoring-alerts.yaml](../monitoring/scoring-alerts.yaml).

### Burn rate et SLO

Le SLO de disponibilité impose 99,5 % de requêtes
sans erreur HTTP 5xx.

Le budget d'erreur est donc de 0,5 %.

Le burn rate mesure la vitesse de consommation
de ce budget.

- 14,4 x 0,5 % = 7,2 %.
- 6 x 0,5 % = 3 %.

La combinaison de fenêtres courtes et longues permet
de détecter les incidents persistants et de limiter
les alertes causées par des pics temporaires.

### Notifications

Alertmanager utilise deux receivers de type Slack :

- slack-ml pour les alertes warning.
- slack-ml-critical pour les alertes critical.

La réception des notifications est testée avec webhook.site.

Une notification de test ScoringTestSlack a été reçue.
La notification ScoringDataDrift a également été reçue
pendant la démonstration du drift.

Le receiver critical est configuré, mais sa réception
n'a pas fait l'objet d'un test dédié.

Les URL de webhook sont conservées dans un Secret Kubernetes
et ne sont pas incluses dans le dépôt Git.

## 4. Démo drift → alerte → ré-entraînement

### Déroulement

Les horaires ci-dessous correspondent à la date
du 16 décembre 2026, heure de Tunis.

| Horodatage | Événement |
|---|---|
| Avant injection | Trafic normal, aucune variable en dérive |
| Avant 13:53 | Injection du drift sur age et credit_amount |
| 13:53:55 | Rapport Evidently avec 10 % de variables en dérive |
| 13:59:39 | Notification ScoringDataDrift reçue sur le webhook de test |
| Après notification | Déclenchement du réentraînement par le webhook CT |
| 14:47:52 | Exécution de la Quality Gate, challenger v14 refusé |
| Fin de démonstration | Retour au trafic normal et drift à 0 % |

### Résultats Evidently

Données de référence : 800 observations.
Données courantes : 5000 observations.
Seuil PSI : 0,25.

| Variable | PSI | Drift |
|---|---:|---|
| age | 0,8011 | Oui |
| credit_amount | 0,3090 | Oui |

Nombre de variables en dérive : 2 sur 20.
Part des variables en dérive : 10 %.

Rapport HTML enregistré dans S3 :

s3://monitoring/drift-reports/drift-20261216T125355Z.html

### Réentraînement continu

Le calcul local Evidently a transmis un événement
au webhook CT avec une réponse HTTP 202.

Run Kubeflow :

69405896-f429-4e84-b507-a2f3cfc5fadf

Source du déclenchement : evidently-drift.
État final : SUCCEEDED.

Les sept composants du pipeline ont terminé :

1. ingest-data
2. validate-data
3. prepare-features
4. train-model
5. evaluate-model
6. register-challenger
7. promotion-gate

### Décision de la Quality Gate

| Métrique | Champion v13 | Challenger v14 |
|---|---:|---:|
| ROC AUC | 0,8026 | 0,8094 |
| Average Precision | 0,6242 | 0,6463 |
| Accuracy | 0,635 | 0,600 |
| Recall | 0,8667 | 0,8833 |
| F1 | 0,5876 | 0,5699 |
| Business Cost | 105 | 108 |

La Quality Gate impose :

- ROC AUC supérieur ou égal à 0,70.
- Coût métier inférieur ou égal à celui du champion.

Le challenger respecte le premier critère.
Son coût métier augmente cependant de 2,86 %.

La promotion est donc refusée.
Le champion v13 reste en production.

Le pipeline a utilisé les données disponibles via
src.download, en l'absence d'un lot récent étiqueté.

Le refus démontre que le système protège le modèle
en production contre une augmentation du coût métier.

### Retour à la normale

Après la reprise du trafic normal :

- Part des variables en dérive : 0 %.
- Trois derniers jobs Evidently terminés avec succès.
- Aucune alerte métier active dans Alertmanager.
- Seule l'alerte technique Watchdog reste active.

## 5. Analyse du canary

La Quality Gate ayant refusé le challenger v14,
le scénario alternatif de l'étape 10.2 a été utilisé.

Une copie de l'image instrumentée 2.1.13 a été publiée
dans le registry local avec le tag 2.1.13-m7-canary.

Les deux images possèdent le même digest SHA256 :

8ac06f26d60d8c8c0a5bfafd1b85971b05841a76feb02f8b564397f5344dfa89

Cette adaptation permet de créer une seconde révision
sans changer le modèle v13 ni son seuil de décision.

### Analyse aux paliers 10 % et 50 %

Révision stable : scoring-model-predictor-00006.
Révision canary : scoring-model-predictor-00007.

| Garde-fou | Palier 10 % | Palier 50 % |
|---|---|---|
| Observabilité | PASS, up=1 | PASS, up=1 |
| Volume stable | 5771 | 5362 |
| Volume canary | 222 | 639 |
| Erreurs 5xx | 0 % | 0 % |
| Latence P95 canary | 4,8 ms | 4,7 ms |
| PSI des scores | 0,056 | 0,027 |
| Taux de refus stable | 58,4 % | 59,3 % |
| Taux de refus canary | 59,0 % | 59,1 % |
| Écart du taux de refus | +0,6 point | -0,2 point |
| Décision | CONTINUE | PROMOTE |

Les six garde-fous sont satisfaits aux deux paliers.

Les fenêtres d'analyse contiennent également du trafic
antérieur aux changements de palier. Les volumes
mesurés ne reflètent donc pas exactement les ratios
de routage configurés.

### Promotion progressive

| Commit | Opération |
|---|---|
| 5289db8 | Déploiement de l'image canary en staging |
| b3fe96a | Canary production à 10 % |
| 1799c54 | Passage à 50 % |
| 0361c95 | Promotion à 100 % |

Le script canary_analysis.py a produit les décisions.
Celles-ci ont été appliquées avec les commandes GitOps
et un push explicite vers lab/m7-monitoring.

### Canary défectueux et rollback

L'image du Lab 5, version 2.0.0, a été déployée
à 10 % du trafic.

Cette image sert le modèle v12 et ne possède pas
l'instrumentation Prometheus du Lab 7.

Révision stable : scoring-model-predictor-00007.
Révision défectueuse : scoring-model-predictor-00008.

| Garde-fou | Résultat |
|---|---|
| Observabilité | FAIL, up=0, HTTP 404 sur /metrics |
| Volume | WAIT |
| Erreurs | WAIT |
| Latence | WAIT |
| Scores | WAIT |
| Décisions | WAIT |

Décision automatique : ROLLBACK.

Commande appliquée :

```bash
uv run python -m pipelines.gitops rollback
git push origin lab/m7-monitoring
```

Le commit 4b341fc a ramené le canary à 0 %.
La révision stable a récupéré 100 % du trafic.

L'alias champion v13 n'a pas été modifié,
car le canary défectueux servait le modèle v12.

### Restauration finale

L'image GHCR 2.1.13 a été restaurée en staging
et en production pour éviter une dépendance
au registry local de démonstration.

| Environnement | Révision | Modèle | Trafic | KServe | Argo CD |
|---|---|---|---|---|---|
| Staging | 00361 | v13 | 100 % | Ready | Synced / Healthy |
| Production | 00009 | v13 | 100 % | Ready | Synced / Healthy |

Commits de restauration : 12f6ea7 et b14845e.

L'endpoint /metrics fonctionne en production.
La configuration GitOps finale ne présente aucune
différence avec celle du commit a50e5b4.

La branche main reste au commit d28aa37.

### Rapports d'analyse

- [Canary 10 %](m7/canary-analysis-10pct.md)
- [Canary 50 %](m7/canary-analysis-50pct.md)
- [Rollback](m7/canary-analysis-rollback.md)

## 6. Améliorations à prévoir

### Automatisation du réentraînement

Déployer le webhook CT dans Kubernetes pour permettre
à Alertmanager de déclencher le pipeline sans
intervention depuis le poste local.

### Données réelles et labels retardés

Collecter les résultats de remboursement des crédits
afin d'évaluer les performances sur les données
récentes étiquetées.

Le drift des entrées ne suffit pas à démontrer
une baisse des performances du modèle.

### Optimisation du modèle

Étudier la calibration des probabilités,
l'optimisation du seuil sur des données de validation
et la recherche d'hyperparamètres afin de réduire
le coût métier des futurs challengers.

### Analyse du canary

Automatiser les paliers de promotion et le rollback.
Utiliser des fenêtres d'observation plus longues
pour obtenir des volumes représentatifs.

### Gestion des alertes

Adapter les fenêtres de burn rate aux SLO métier.
Tester les notifications critical et réduire
les alertes temporaires ou redondantes.

### Rétention et sécurité

Définir des politiques de rétention pour Prometheus,
Loki et les rapports Evidently.

Limiter l'accès aux journaux, protéger les secrets
et éviter de collecter des données personnelles
non nécessaires au monitoring.

### Équité du modèle

Compléter les métriques par groupe avec des analyses
de performance et d'équité, dans la continuité du Lab 8.

## Annexe — Captures de validation

### Absence de drift avant injection

![Grafana sans drift](m7/screenshots/grafana-no-drift.png)

### Rapport Evidently

![Rapport Evidently](m7/screenshots/evidently-normal.png)

### Détection du drift dans Alertmanager

![Alertmanager](m7/screenshots/alertmanager-drift.png)

### Notification ScoringDataDrift

![Notification Slack](m7/screenshots/slack-notification.png)

### Réentraînement Kubeflow

![Pipeline CT](m7/screenshots/kubeflow-retraining.png)


## Annexe — Compatibilité Grafana

Le conteneur Grafana 13.2.3 utilisé ne dispose pas
des exécutables test et sh.

La fonction dashboards_ok du script check.sh
a été adaptée pour vérifier le fichier JSON
depuis le conteneur grafana-sc-dashboard.

Les deux conteneurs partagent le volume
sc-dashboard-volume monté dans /tmp/dashboards.

La présence du fichier, son contenu JSON,
son titre et son UID ont été vérifiés.

Les critères de validation restent inchangés.

## Annexe — Renommage de la branche

Les expérimentations du Lab 7 ont été réalisées
sur lab/m7-monitoring.

Après validation 15/15, cette branche a été renommée
Ons/m7-monitoring pour respecter la convention
de nommage des labs précédents.

L'ancienne branche distante a été supprimée.
La branche main reste inchangée.
