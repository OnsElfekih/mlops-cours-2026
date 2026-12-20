# Extension d'Eya — `ext/drift-predictions` : drift sur les prédictions ★★★ (C5)

*Brouillon de la page du rapport (section 8 de `docs/rapport-technique.md`).*

**Objectif.** Le Lab 7 surveille ce que le modèle *reçoit* (drift des features). L'extension
surveille ce qu'il *répond* (distribution des scores, taux de refus) et ce qu'il *vaut*
réellement (ROC AUC et coût métier sur une vérité terrain qui arrive en retard), avec deux
alertes distinctes et un branchement sur le ré-entraînement du Lab 6.

**Architecture (ce qui s'ajoute au socle).**

- API : chaque prédiction reçoit un `prediction_id`, renvoyé au client et journalisé avec un
  horodatage UTC, le score, la décision et la version du modèle (`packaging/app/serve.py`).
- CronJob `scoring-prediction-drift` (toutes les 15 min, `monitoring/prediction-drift/`) :
  lit la fenêtre de 60 min dans Loki, l'archive sur S3 (SeaweedFS, une partition par jour),
  calcule le PSI des scores et l'écart du taux de refus par rapport à `baseline.json` (scores
  du champion sur le jeu de test), produit un rapport Evidently, rapproche les labels arrivés
  (24 h) par identifiant, calcule ROC AUC et coût (FN = 5, FP = 1, `dataset.yaml`) et pousse
  les métriques au Pushgateway.
- Simulateur de vérité terrain (`simulate_ground_truth.py`) : labels du jeu de test publiés
  avec une date de disponibilité future ; option `--concept-drift` (le monde change, pas les
  features).
- Alertes `ScoringPredictionDrift` (avertissement, sans labels) et
  `ScoringPerformanceDegraded` (critique, `ct_trigger="true"` → webhook du Lab 6), runbooks,
  dashboard Grafana `scoring-prediction-drift`. Seuils et fenêtres : `config.yaml`.

**Démonstration** (`PUSH_DEMO=1 ./monitoring/prediction-drift/verify.sh`, 600 demandes,
modèle v13, 11/11 vérifications) :

| Scénario | PSI des scores | Taux de refus (réf. 58,5 %) | Vérité terrain | Alerte |
|---|---|---|---|---|
| Trafic normal | 0,015 | 56,0 % | AUC 0,815 | aucune |
| Features × 1,5 + 40 % de concept drift | 0,46 | 78,8 % | en attente | drift des prédictions, immédiate |
| Labels arrivés (+1 min) | 0,46 | 78,8 % | AUC 0,647 (réf. 0,803), coût 0,965 (réf. 0,525) | performance dégradée → ré-entraînement |

[Capture : dashboard Grafana `scoring-prediction-drift` pendant la démo.]

**Fausses alertes.** Seuil PSI 0,25 : marge d'un facteur 15 sur le bruit du trafic normal
(0,015). Minimum de 300 prédictions par fenêtre et de 200 labels : sous 200 labels, l'erreur
type de l'AUC (≈ 0,037) rend une baisse de 0,05 indiscernable du hasard. Le drift des scores
seul n'est qu'un avertissement : une population plus risquée *doit* être plus refusée.

**Tests.** `tests/test_prediction_drift.py` (16 tests) : schéma du journal, identifiant
renvoyé par l'API, lot non dérivé sans alerte, lot dérivé avec alerte, fenêtre trop petite,
labels en retard et identifiants inconnus, coût métier, dégradation, séquence complète du job
avec horloge simulée, concordance du PSI avec Evidently. Script rejouable `verify.sh`.

**ADR.** [ADR-0001](adr/0001-surveiller-les-predictions-avant-la-verite-terrain.md) : quels
signaux surveiller sans labels, et pourquoi seule la vérité terrain déclenche le
ré-entraînement.

**Limites et suite.** `baseline.json` est à régénérer à chaque nouveau champion (métrique
`ml_prediction_baseline_mismatch`). Les labels sont simulés : en production, leur délai réel
(des mois) demande une fenêtre de jointure bien plus longue. L'identifiant n'est en production
qu'après le déploiement de la nouvelle image de l'API.
