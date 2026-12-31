# ADR-0002 — Surveiller les prédictions sans labels, ne ré-entraîner que sur la vérité terrain

- **Statut :** accepté
- **Date :** 2026-12-20
- **Auteur(s) :** @Eya0519
- **Relu par :** @OnsElfekih
- **Périmètre :** extension ext/drift-predictions (branche `eya/extension`)
- **Liens :** déclaration d'extension drift-predictions ; runbooks `ScoringPredictionDrift`,
  `ScoringPerformanceDegraded` ; `monitoring/prediction-drift/`

## Contexte

Le Lab 7 surveille ce que le modèle **reçoit** (drift des 20 features). Il ne dit rien de ce
que le modèle **répond** ni de ce qu'il **vaut**. En crédit, la vérité terrain (le client
a-t-il fait défaut ?) arrive des mois après la décision : pendant ce délai, la seule
information disponible est la sortie du modèle. Une erreur coûte cher et de façon
asymétrique (FN = 5, FP = 1 dans `dataset.yaml`) : rater une dégradation coûte plus qu'une
fausse alerte, mais un ré-entraînement inutile mobilise le pipeline du Lab 6 et un canary.
Contraintes : poste local (kind), stack Lab 7 déjà en place (Prometheus, Alertmanager,
Grafana, Loki, Pushgateway, SeaweedFS), pas de vrais labels (simulés depuis le jeu de test).

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| A. Une seule alerte sur les scores (PSI), branchée sur le ré-entraînement | Simple, réagit tôt | Un drift des scores n'est pas une erreur : une population plus risquée doit être plus refusée. Ré-entraînements inutiles |
| B. Seulement la vérité terrain (AUC, coût) | Signal certain | Arrive trop tard : des semaines de mauvaises décisions avant l'alerte |
| C. **Deux alertes distinctes** : drift des prédictions (tôt, avertissement) et dégradation de performance (tard, critique, déclenche le ré-entraînement) | Prévient tôt sans sur-réagir, ré-entraîne sur une preuve | Deux seuils à régler, une jointure prédiction-label à maintenir |
| D. Statu quo (drift des features du Lab 7) | Rien à faire | Aveugle au « concept drift » : features stables, monde changé |

## Décision

Nous retenons **C**.

- **Signaux sans labels**, calculés par un CronJob toutes les 15 min sur une fenêtre glissante
  de 60 min comparée à `baseline.json` (scores du champion sur le jeu de test) : PSI de la
  distribution des scores (seuil 0,25, la même échelle que le Lab 7) et écart absolu du taux
  de refus (seuil 15 points). Au moins 300 prédictions, sinon pas de verdict.
- **Vérité terrain** : chaque prédiction a un `prediction_id` (renvoyé et journalisé) ; le job
  archive la fenêtre sur S3 (Loki ne garde pas les journaux assez longtemps) et rapproche les
  labels arrivés sur 24 h. Au moins 200 labels ; alerte si l'AUC baisse de plus de 0,05 ou si
  le coût moyen par décision augmente de plus de 20 %.
- **Seule l'alerte de performance porte `ct_trigger="true"`** et déclenche le ré-entraînement
  du Lab 6 via Alertmanager.

Chiffres qui ont guidé les seuils (exécution locale du job et du simulateur, 600 demandes,
modèle v13) : trafic normal, PSI 0,015 et taux de refus 56 % contre 58,5 % (pas d'alerte) ;
features × 1,5 et 40 % de « concept drift », PSI 0,464 et taux de refus 78,8 % dès la
première exécution, puis, une fois les labels arrivés, ROC AUC 0,647 contre 0,803 et coût
par décision 0,965 contre 0,525. Le seuil PSI 0,25 laisse donc une marge d'un facteur 15 sur
le bruit normal. Sur 200 labels (≈ 30 % de « bad »), l'erreur type de l'AUC est d'environ
0,037 (formule de Hanley et McNeil, AUC 0,80) : une baisse de 0,05 représente ~1,4 erreur
type. Plus bas, on alerterait sur la variation d'échantillonnage ; d'où aussi le minimum de
200 labels.

Le PSI d'alerte est calculé par `pred_drift.psi` (déciles de la référence, testé) ; Evidently
produit le rapport HTML. Les deux concordent sur le verdict (test `test_psi_maison_et_evidently_concordent`).

## Conséquences

- **Positives :** l'alerte précoce arrive à la première exécution du job après la dérive,
  la dégradation est confirmée avant tout ré-entraînement ; la jointure par identifiant
  rend le coût métier réel mesurable ; seuils et fenêtres versionnés dans `config.yaml`.
- **Négatives / dette acceptée :** `baseline.json` est liée à une version du modèle : à
  régénérer à chaque nouveau champion (la métrique `ml_prediction_baseline_mismatch` le
  signale). Les fenêtres de 60 min qui se chevauchent sont archivées plusieurs fois (dédupliquées
  à la lecture) : acceptable à ce volume, à revoir au-delà de ~1 M prédictions/jour. Le
  taux de refus recoupe en partie `ScoringPositiveRateShift` du Lab 7 (qui compare à 6 h et
  non à la référence d'entraînement). Les labels sont simulés : en production, le délai réel
  (mois) imposerait une fenêtre de jointure bien plus longue.
- **Vérification :** `tests/test_prediction_drift.py` (lot non dérivé sans alerte, lot dérivé
  avec alerte, labels en retard, identifiants inconnus, coût) ;
  `monitoring/prediction-drift/verify.sh` rejoue la démo de bout en bout ; alertes et
  dashboard `scoring-prediction-drift` dans Grafana.

## Acceptation commune

Décision acceptée le 31 décembre 2026. Revue GitHub : PR #35 et PR #42.
