# Rapport — Lab 7 : monitoring du modèle de scoring

Cluster kind `mlops-lab`, 18 décembre 2026. Les heures sont en heure locale (UTC+1).
Branche de travail : `eya/m7-observabilite`, suivie par les Applications Argo CD
`scoring-staging` et `scoring-prod` de mon cluster : toutes les opérations GitOps du lab
(`pipelines.gitops … --push`, `canary_analysis.py --apply --push`, webhook de ré-entraînement)
y ont été poussées avec `GITOPS_BRANCH=eya/m7-observabilite`.

## 1. Architecture déployée

### Architecture

```text
             monitoring/traffic.py (20 req/s, normal ou dérivé)
                                  │  Host: scoring-model-predictor.scoring.example.com
                                  ▼
  Git (eya/m7-observabilite) ──► Argo CD ──► InferenceService scoring-model (KServe / Knative)
                                              ├─ révision stable  ─┐  /metrics (port 8000)
                                              └─ révision canary  ─┤  stdout : 1 ligne JSON / prédiction
                                                                   │
            PodMonitor scoring-api (label revision) ◄──────────────┤
                         │                                         ▼
  PrometheusRule ──► Prometheus ◄── Pushgateway            Alloy ──► Loki
  scoring.rules /        │              ▲                            │
  scoring.alerts         │              │ ml_drift_*                 │ demandes réelles (60 min)
                         │     CronJob scoring-drift (Evidently) ◄───┘
                         │      référence : train.csv (DVC, S3) ── rapport HTML ──► S3 monitoring/
                         ▼
                   Alertmanager ──► AlertmanagerConfig scoring-slack ──► webhook (Slack / webhook.site)
                         │
                      Grafana (dashboard scoring-overview, ConfigMap versionnée)

  Ré-entraînement : calc_drift.py ──POST /drift──► webhook CT (:8095) ──► KFP ct-pipeline
                    ──► MLflow (Quality Gate) ──► [si promotion : commit modèle + canary via Git]
  Canary : canary_analysis.py ──► PromQL par révision ──► décision ──► commit gitops ──► Argo CD
```

### Composants

| Composant | Rôle |
|---|---|
| KServe / Knative | Serving du modèle, révisions et répartition du trafic (canary) |
| Argo CD | Synchronisation du cluster avec la branche Git |
| PodMonitor | Collecte des métriques de chaque pod, avec le label `revision` |
| Prometheus | Stockage des métriques, règles d'enregistrement et d'alerte |
| Grafana | Dashboard `scoring-overview` (SLO, modèle, drift, infra, logs) |
| Alloy | Collecte des journaux des pods |
| Loki | Centralisation des journaux (dont le journal JSON des prédictions) |
| Evidently | Calcul du drift (PSI par variable) et rapport HTML |
| Pushgateway | Publication des métriques du CronJob de drift |
| Alertmanager | Routage des alertes vers le webhook Slack |
| Kubeflow Pipelines | Pipeline de ré-entraînement `ct-pipeline` |
| MLflow | Runs, registre de modèles, alias `@champion` |
| SeaweedFS (S3) | Données DVC, artefacts MLflow, rapports de drift |

## 2. Instrumentation et dashboard

### Métriques exposées par l'API

| Métrique | Type | Labels applicatifs | Utilité |
|---|---|---|---|
| `http_requests_total` | Counter | `method`, `handler`, `code` | Trafic, erreurs HTTP, SLO de disponibilité |
| `ml_inference_latency_seconds` | Histogram | — | Latence P95 / P99 |
| `ml_predictions_total` | Counter | `outcome` | Nombre et taux de décisions positives (refus) |
| `ml_prediction_score` | Histogram | — | Distribution des scores |
| `ml_predictions_by_group_total` | Counter | `attribute`, `group`, `outcome` | Taux de refus par groupe sensible (`dataset.yaml`), cardinalité bornée (`other`) |
| `ml_model_info` | Info | `api_version`, `model`, `model_version`, `threshold` | Version et seuil servis par révision |

Le PodMonitor ajoute `revision`, `isvc`, `namespace` et `pod` à toutes les séries : c'est ce qui
permet de comparer une révision stable et un canary. Chaque prédiction est aussi journalisée en
JSON sur la sortie standard (collectée par Alloy, stockée dans Loki, relue par le job de drift).

Déploiement de l'API instrumentée (étape 2) : la CI a publié `ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.13`.
Sur ma branche : `gitops(staging) … 2.1.13` (15:23), puis canary 10 % en production (15:29).
Contrôle de fumée : la route `latest-` expose `ml_model_info{api_version="2.1.13",model_version="13"}`,
la route `prev-` (ancienne image, 2.1.57) répond `404` sur `/metrics`. Promotion à 100 % à 15:37.

### Trafic normal

Trafic normal de 15:45 à 16:01 (≈ 20 req/s, 0 erreur, ≈ 58 % de décisions « bad »). Job de
drift sur 5 000 demandes : 0 variable sur 20 en dérive (PSI maximal : `credit_amount` 0,147,
`age` 0,094).

![Dashboard Grafana en trafic normal](m7/eya/screenshots/grafana-normal.png)

![Dashboard Grafana en trafic normal : drift, infra, logs](m7/eya/screenshots/grafana-normal-bottom.png)

![Rapport Evidently en trafic normal](m7/eya/screenshots/evidently-normal.png)

### Trafic dérivé

À partir de 16:01, `traffic.py --mode drift --drift age=0.6 --drift credit_amount=2.5` : le taux
de décisions « bad » passe de ≈ 58 % à ≈ 67 %, la carte de chaleur des scores se décale vers le
haut et la rangée Drift passe au rouge pour `age` et `credit_amount`.

![Dashboard Grafana pendant le drift](m7/eya/screenshots/grafana-drift.png)

![Dashboard Grafana pendant le drift : drift, infra, logs](m7/eya/screenshots/grafana-drift-bottom.png)

![Rapport Evidently pendant le drift](m7/eya/screenshots/evidently-drift.png)

### Journalisation

Les prédictions arrivent dans Loki (`{namespace="scoring", container="kserve-container"}`), une
ligne JSON par demande (entrées, score, décision, version). Le job de drift relit ces lignes sur
les 60 dernières minutes : ce sont les vraies demandes de production qui sont comparées à la
référence, pas un fichier fabriqué à la main.

## 3. Alertes

| Alerte | Condition | Durée | Sévérité | Runbook |
|---|---|---|---|---|
| ScoringHighLatency | P95 sur 5 min > 0,2 s | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringhighlatency) |
| ScoringErrorBudgetBurn | Burn rate > 14,4 sur 1 h **et** 5 min (SLO 99,5 %) | 2 min | critical | [Runbook](../monitoring/runbooks.md#scoringerrorbudgetburn) |
| ScoringDataDrift | `ml_drift_detected == 1`, valeur `ml_drift_share` | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringdatadrift) |
| ScoringPositiveRateShift | \|taux positif 5 min − taux positif 6 h\| > 0,10, avec un volume minimal | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringpositiverateshift) |
| ScoringNoReplicaAvailable | Aucun réplica disponible pour `scoring-model-predictor-*` | 2 min | critical | [Runbook](../monitoring/runbooks.md#scoringnoreplicaavailable) |
| ScoringDriftJobStale | `time() - max(push_time_seconds{job="scoring-drift"}) > 2700` | 5 min | warning | [Runbook](../monitoring/runbooks.md#scoringdriftjobstale) |

### Burn rate et SLO

Le SLO est de 99,5 % de requêtes réussies sur 30 jours, soit un budget de 0,5 % d'erreurs. Un
seuil brut (« plus de 1 % d'erreurs ») réveille l'astreinte pour un pic d'une minute sans effet
sur le SLO, et reste muet face à une fuite lente qui épuise le budget. Un burn rate de 14,4
signifie que 2 % du budget mensuel part en une heure : cela justifie une page. La double fenêtre
(1 h pour la significativité, 5 min pour la fraîcheur) évite à la fois les fausses alertes et une
alerte qui reste active une heure après la fin de l'incident. Le taux de refus et le drift n'ont
pas de SLO : ils sont comparés à une référence (6 h glissantes, données d'entraînement).

### Notifications

L'AlertmanagerConfig `scoring-slack` route les alertes `team=ml-platform` vers `slack-ml`, et
celles de sévérité `critical` vers `slack-ml-critical`. L'URL du webhook n'est pas dans Git : elle
est lue dans le Secret `slack-webhook`. Pour le lab, l'URL est celle de webhook.site, qui affiche
le JSON reçu (`attachments[0].title` = `[FIRING] ScoringDataDrift`). L'alerte de test de
l'étape 8.3 (`ScoringTestSlack`) suit le même chemin.

![Alertmanager pendant le drift](m7/eya/screenshots/alertmanager-drift.png)

![Notification reçue sur webhook.site](m7/eya/screenshots/slack-notification.png)

![Alerte de test de l'étape 8.3 reçue sur webhook.site](m7/eya/screenshots/slack-test.png)

## 4. Démo drift → alerte → ré-entraînement

### Déroulement

| Horodatage | Événement |
|---|---|
| 15:45–16:01 | Trafic normal ; job de drift : 0/20 variable en dérive |
| 16:01:09 | Début du trafic dérivé (`age` × 0,6, `credit_amount` × 2,5) |
| 16:09:37 | Job de drift : 2/20 variables en dérive (part 0,10), rapport Evidently `drift-20261218T150937Z.html` |
| 16:09:50 | `ScoringDataDrift` passe `Pending` (une alerte par variable : `age`, `credit_amount`) |
| 16:10:14 | Webhook CT : HTTP 202, run KFP `888d9a0a-a1a5-4371-b69c-a94c7a1ba01a` |
| 16:14:53 | `ScoringDataDrift` `Firing` |
| ≈ 16:14 | Run KFP `SUCCEEDED` ; Quality Gate : challenger v16 refusé, `@champion` inchangé |
| 16:26:21 | Notification `[FIRING] ScoringDataDrift` reçue sur webhook.site |
| 16:27 | Fin de la démonstration, retour au trafic normal |

### Résultats Evidently

| Variable | PSI | Drift |
|---|---:|---|
| age | 4,196 | Oui |
| credit_amount | 1,385 | Oui |
| purpose | 0,074 | Non |
| duration | 0,059 | Non |
| employment | 0,058 | Non |

Les 15 autres variables restent sous 0,06. Seules les deux variables déformées dépassent le seuil
de 0,25, très largement : le PSI mesure une ampleur, pas une significativité statistique.

### Ré-entraînement continu

Le webhook du Lab 6 tourne sur le poste avec `CT_AUTO_PROMOTE=0` (le canary éventuel est laissé
à l'analyse de l'étape 10) et `GITOPS_BRANCH=eya/m7-observabilite`. Il est appelé avec la même
mesure de drift que le CronJob (`calc_drift.py` avec `CT_WEBHOOK_URL=http://localhost:8095/drift`) :
il lance `ct-pipeline` dans KFP, qui ré-entraîne, enregistre le challenger dans MLflow et applique
la Quality Gate.

![Run de ré-entraînement dans Kubeflow](m7/eya/screenshots/kubeflow-retraining.png)

### Décision de la Quality Gate

| Métrique | Champion v14 | Challenger v16 |
|---|---:|---:|
| ROC AUC | 0,8094 | 0,8094 |
| Average Precision | 0,6463 | 0,6463 |
| Accuracy | 0,600 | 0,600 |
| Recall | 0,8833 | 0,8833 |
| F1 | 0,5699 | 0,5699 |
| Business Cost | 108 | 108 |

Le challenger n'améliore pas le champion (mêmes données d'entraînement, mêmes hyperparamètres) :
`validation_status=failed`, `promotion=rejected`. `@champion` reste v14, aucun commit de modèle
ni de canary n'est poussé. C'est le comportement attendu : un drift déclenche un ré-entraînement,
pas une mise en production automatique.

## 5. Analyse du canary

### Paliers 10 % et 50 % : promotion

Nouvelle image `localhost:5001/scoring-api:2.1.13-m7-canary` : staging (16:16), puis canary 10 %
en production (16:17), analyse après 180 s de trafic, `--apply --push` vers 50 % (16:20), analyse
après 120 s, `--apply --push` vers 100 % (16:23). Rapports : `reports/m7/eya/canary-analysis-10pct.md`
et `reports/m7/eya/canary-analysis-50pct.md`.

| Garde-fou | Palier 10 % | Palier 50 % |
|---|---|---|
| Observabilité | PASS, up=1 | PASS, up=1 |
| Volume stable / canary | 5537 / 378 | 3782 / 1567 |
| Erreurs 5xx canary | 0 % | 0 % |
| Latence P95 canary | 4,8 ms (stable 4,8 ms) | 4,8 ms (stable 4,8 ms) |
| PSI des scores | 0,132 | 0,004 |
| Taux de décision positive | 63,3 % contre 61,6 % | 58,2 % contre 58,6 % |
| Décision | CONTINUE → canary 50 | PROMOTE → promote |

### Canary défectueux : retour arrière

Canary 10 % de l'image `2.0.0` (API sans `/metrics`) à 16:23, 90 s de trafic, analyse
(`reports/m7/eya/canary-analysis-rollback.md`) : `observabilité` FAIL (canary non scrapé, up=0),
les autres garde-fous en WAIT faute de métriques. Décision **ROLLBACK**, appliquée par
`--apply --push` : `gitops(prod): rollback 0% 2.0.0` (16:26). Un canary qu'on ne peut pas mesurer
n'est pas promu. Retour au palier 100 % de l'image validée par
`gitops deploy --env prod --canary 100 --push` (16:27).

### Historique GitOps

```text
09e728b gitops(prod): canary 100% 2.1.13-m7-canary
7628113 gitops(prod): rollback 0% 2.0.0
8cf5f51 gitops(prod): canary 10% 2.0.0
7656539 gitops(prod): promote 100% 2.1.13-m7-canary
21f98b9 gitops(prod): canary 50% 2.1.13-m7-canary
8511625 gitops(prod): canary 10% 2.1.13-m7-canary
8f918ef gitops(staging): localhost:5001/scoring-api:2.1.13-m7-canary
05e69a3 gitops(prod): promote 100% 2.1.13
78cecca gitops(prod): canary 10% 2.1.13
63caedb gitops(staging): ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.13
```

État final : `scoring-model  READY=True  LATEST=100`, révision `scoring-model-predictor-00014`,
`/version` = `{"version":"2.1.13-m7-canary","model_version":"13"}` ; Applications Argo CD
`scoring-staging` et `scoring-prod` : Synced / Healthy.

## 6. Améliorations à prévoir

- **Ré-entraînement déclenché par Alertmanager** : un récepteur `webhookConfigs` vers l'endpoint
  `/alertmanager` du webhook CT, déployé dans le cluster ; un silence suspendrait alors aussi le
  ré-entraînement.
- **Vérité terrain retardée** : joindre les remboursements réels aux prédictions journalisées
  pour suivre la performance réelle (ROC AUC, coût métier), pas seulement la dérive des entrées.
- **Burn rate multi-fenêtres** : ajouter le couple 6 h / 30 min (burn rate 6) en `warning` pour les
  fuites lentes, et un SLO de latence.
- **Rétention et accès aux journaux** : les prédictions sont des données personnelles ; rétention
  courte dans Loki, accès restreint, pseudonymisation des champs sensibles.
- **Analyse du canary automatisée** : exécuter `canary_analysis.py` dans un job périodique (ou
  Argo Rollouts / Flagger) plutôt qu'à la main.
- **Ressources de la stack** : Grafana 13 dépasse 384 Mio au chargement du dashboard complet
  (OOMKilled) ; limite portée à 1 Gio dans `monitoring/values-monitoring.yaml`.
