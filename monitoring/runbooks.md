# Runbooks — service de scoring

Une section par alerte de `monitoring/scoring-alerts.yaml`. Chaque section répond à trois
questions : qu'est-ce que ça veut dire, comment confirmer, que faire. Les commandes supposent
les port-forwards du Lab 7 (Prometheus :9090, Grafana :3000) et `make pf`.

## ScoringHighLatency

**Signification** : la latence P95 de `/predict` dépasse 200 ms depuis 5 minutes.

**Confirmer** : dashboard `scoring-overview`, rangée « SLO », panneau P95 ; comparer avec le
RPS et le CPU des pods (rangée « Infra »).

```promql
histogram_quantile(0.95, sum by (revision, le) (rate(ml_inference_latency_seconds_bucket{namespace="scoring"}[5m])))
```

**Agir** :
- Une seule révision lente (canary) : `uv run python monitoring/canary_analysis.py`, puis
  rollback si la décision le demande.
- Toutes les révisions lentes et CPU saturé : vérifier que l'autoscaler a ajouté des pods
  (`kubectl get kpa -n scoring`), augmenter `maxReplicas` ou la limite CPU par un commit.
- Lots très gros (`/predict` avec des centaines d'instances) : voir le client, `MAX_BATCH`.

## ScoringErrorBudgetBurn

**Signification** : le budget d'erreur du SLO de disponibilité (99,5 % de requêtes sans 5xx)
se consomme 14,4 fois (fenêtre 1 h) ou 6 fois (fenêtre 6 h) trop vite. Critique.

**Confirmer** :

```promql
sum by (revision, code) (rate(http_requests_total{namespace="scoring",handler="/predict"}[5m]))
```

Logs dans Grafana (Explore, source Loki) :
`{namespace="scoring", container="kserve-container"} |= "Error"`.

**Agir** :
- Erreurs sur la seule révision canary : rollback immédiat
  (`uv run python -m pipelines.gitops rollback --push`).
- Erreurs partout après un déploiement : revenir à l'image précédente par un commit.
- Pods qui redémarrent (`kubectl get pods -n scoring`) : `kubectl describe pod`, OOMKilled ?

## ScoringDataDrift

**Signification** : le job Evidently (CronJob `scoring-drift`) mesure, sur la dernière heure
de demandes, une distribution d'au moins une variable trop éloignée des données
d'entraînement (PSI > 0,25). La valeur de l'alerte est la part de variables en dérive.

**Confirmer** :
- Dashboard, rangée « Drift » : quelles variables, depuis quand.
- Rapport HTML du dernier run : `aws-lab s3 ls s3://monitoring/drift-reports/`.
- Logs du job : `kubectl logs -n monitoring -l job-name=<dernier job>`.

**Agir** :
- Vérifier d'abord la qualité des données (bug d'un client, changement d'unité) : un drift
  n'est pas toujours un changement de population.
- Changement réel de population : déclencher le ré-entraînement continu (Lab 6), puis
  suivre le canary du nouveau modèle (`monitoring/canary_analysis.py`).
- Faux positif répété : trop peu de demandes (`ml_drift_current_rows`) ou seuil trop bas.

## ScoringPositiveRateShift

**Signification** : le taux de décisions positives (ici : refus de crédit) des 5 dernières
minutes s'écarte de plus de 10 points de celui des 6 dernières heures.

**Confirmer** : dashboard, rangée « Modèle » : taux de refus global et par groupe sensible.
Le score moyen a-t-il bougé aussi ? Si oui : changement des demandes (voir le drift) ; si non :
changement de seuil ou de version (comparer `ml_model_info` par révision).

**Agir** : drift → voir `ScoringDataDrift` ; nouvelle version → analyse du canary ; écart
concentré sur un groupe sensible → prévenir le responsable conformité (Lab 8).

## ScoringNoReplicaAvailable

**Signification** : aucun pod de l'InferenceService `scoring-model` n'est prêt en production.

**Confirmer** : `kubectl get isvc,revisions,pods -n scoring` ; état de l'application Argo CD
`scoring-prod`.

**Agir** : `kubectl describe pod` (image introuvable, sonde en échec, OOMKilled) ; corriger par
un commit (image, ressources) et laisser Argo CD synchroniser.

## ScoringDriftJobStale

**Signification** : le job de drift n'a rien publié dans le Pushgateway depuis 45 minutes :
le drift n'est plus surveillé.

**Confirmer** : `kubectl get cronjob,jobs -n monitoring` ; logs du dernier pod du job.

**Agir** : causes fréquentes : image absente du registry, Secret `s3-credentials` manquant
dans `monitoring`, Loki ou Pushgateway injoignable, ConfigMap `scoring-drift-reference`
absente. Relancer à la main : `kubectl create job --from=cronjob/scoring-drift manual-$(date +%s) -n monitoring`.

## ScoringPredictionDrift

*Extension drift-predictions* (`monitoring/prediction-drift/alerts.yaml`).

**Signification** : sur la dernière fenêtre (60 min), la distribution des scores renvoyés par
l'API s'écarte de la référence (`baseline.json`, jeu de test du champion) : PSI > 0,25, ou
le taux de refus est à plus de 15 points de la référence. Aucun label n'est nécessaire :
c'est le signal **précoce**. Il ne prouve pas que le modèle se trompe (une population plus
risquée doit être plus souvent refusée).

**Confirmer** : dashboard `scoring-prediction-drift`, rangée « Drift des prédictions » ;
rapport Evidently `s3://monitoring/prediction-drift-reports/` ; logs du dernier job.

```promql
ml_prediction_score_psi{model="scoring-model"}
ml_prediction_decision_rate{model="scoring-model"} - ml_prediction_decision_rate_reference
```

**Agir** :
- `ml_prediction_baseline_mismatch == 1` : un nouveau modèle est en production avec
  l'ancienne référence. Régénérer : `uv run python monitoring/prediction-drift/make_baseline.py`,
  commit, reconstruire l'image du job.
- `ScoringDataDrift` actif aussi : la population a changé (features), voir ce runbook.
- Scores qui dérivent sans drift des features : version, seuil ou pré-traitement modifiés ;
  comparer `ml_model_info` et l'analyse du canary.
- Ne pas ré-entraîner sur ce seul signal : suivre la vérité terrain (alerte suivante).

## ScoringPerformanceDegraded

**Signification** : sur les prédictions dont le label est arrivé (24 h, au moins 200
labels), la ROC AUC a baissé de plus de 0,05 ou le coût moyen par décision (FN = 5, FP = 1)
a augmenté de plus de 20 % par rapport à la référence. C'est le signal **confirmé**. Critique :
l'alerte porte `ct_trigger="true"`, Alertmanager appelle le webhook de ré-entraînement du
Lab 6.

**Confirmer** : dashboard, rangée « Vérité terrain » (AUC, coût, couverture des labels).

```promql
ml_ground_truth_roc_auc{model="scoring-model"}
ml_ground_truth_cost_per_decision{model="scoring-model"}
ml_ground_truth_coverage{model="scoring-model"}
```

**Agir** :
- Couverture faible ou `ml_ground_truth_unknown_labels` élevé : jointure cassée (API sans
  `prediction_id`, archive S3 manquante) plutôt que modèle dégradé.
- Sinon : suivre le run de ré-entraînement (`curl localhost:8095/runs`, Lab 6) ; le nouveau
  champion passe par le canary. Après promotion, régénérer `baseline.json`.
- Coût en hausse sans baisse d'AUC : le classement tient, c'est le seuil qui n'est plus bon
  (part de mauvais payeurs différente) ; revoir `decision_threshold`.

## ScoringPredictionDriftJobStale

**Signification** : le job `scoring-prediction-drift` n'a rien publié depuis 45 minutes.

**Confirmer / Agir** : `kubectl get cronjob,jobs -n monitoring -l app=scoring-prediction-drift`,
logs du dernier pod. Causes : image absente du registry, Secret `s3-credentials`, Loki ou
Pushgateway injoignable. Relancer :
`kubectl create job --from=cronjob/scoring-prediction-drift manual-$(date +%s) -n monitoring`.
