# Journal de bord du binôme

<!--
Mode d'emploi (à garder en tête du fichier) :
- Une entrée par séance (et par session de travail importante hors séance), la plus récente en bas.
- 3 à 5 lignes : qui a piloté, ce qui a été fait, ce qui a bloqué ou ce qui a été appris,
  la prochaine étape. Pas de roman : c'est un outil de pilotage, pas un rapport.
- Titre d'entrée au format exact « ## S<n> — AAAA-MM-JJ — <sujet> » (date réelle) :
  le pré-contrôle de rendu (make check-m10) compte les entrées datées.
- Liez les PR, issues et ADR (#12, docs/adr/0003-...). Les problèmes non résolus restent
  visibles : c'est précisément ce qui aide l'enseignant à vous débloquer.
- L'entrée d'exemple ci-dessous (date AAAA-MM-JJ) n'est pas comptée ; supprimez-la
  quand vous aurez écrit la vôtre.
-->

**Binôme :** [À compléter : @pseudo-github-1 (Prénom Nom), @pseudo-github-2 (Prénom Nom)]
**Repo :** [À compléter : https://github.com/VOTRE_USER/mlops-cours-2026]
**Dataset :** [À compléter : german-credit (fil rouge) ou nom du dataset validé + lien de l'issue]
**Extensions :** [À compléter à la S8 : @pseudo-1 → ext/<nom> · @pseudo-2 → ext/<nom>]

## S0 — AAAA-MM-JJ — Exemple d'entrée (à supprimer)

- **Pilote / copilote :** @alice / @bob
- **Fait :** Lab 1 étapes 1 à 5 ; `dvc push` OK ; premier run MLflow dans l'expérience `scoring` (#3).
- **Bloqué / appris :** `dvc push` refusé (identifiants absents de `.dvc/config.local`, corrigé).
- **Prochaine étape :** Bob pilote le Lab 1 étapes 6-8 ; ouvrir l'ADR 0001 (métrique de promotion).

<!-- Vos entrées commencent ici. Modèle :

## S1 — AAAA-MM-JJ — Lab 0 : setup

- **Pilote / copilote :**
- **Fait :**
- **Bloqué / appris :**
- **Prochaine étape :**

-->

## S10 — 2026-12-20 — Extension drift-predictions (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** Lab 7 revérifié sur `main` (15/15) ; extension drift-predictions : identifiant de prédiction dans l'API, CronJob (archive S3, PSI des scores, taux de refus, vérité terrain différée, coût métier), deux alertes + runbooks, dashboard Grafana, ADR-0001, 16 tests, `verify.sh` 11/11.
- **Bloqué / appris :** build de l'image du job très lent (PyPI) ; `check-m7` a besoin de trafic récent avec l'en-tête `Host` de l'InferenceService.
- **Prochaine étape :** relecture de la PR par @OnsElfekih ; déployer la nouvelle image de l'API pour que le job voie les identifiants en production.

## S8 — 2026-12-20 — Lab 8 : audit de gouvernance (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** Trivy de l'image du Lab 4 (51 CVE HIGH) puis image durcie `scoring-api:distroless` (DHI Python 3.12, non-root, sans shell : 19 HIGH, 0 CRITICAL) ; ModelScan (pickle piégé CRITICAL, ONNX ignoré, skops `numpy.dtype`) ; Fairlearn et atténuations pour `age`, `personal_status`, `foreign_worker` sur le champion v14 ; SHAP global + 3 explications locales ; Model Card (11 sections) et rapport AI Act / RGPD ; RBAC `scoring-sa` (overlay prod) et External Secrets pour `s3-credentials`. Premier contrôle à 28/29. Le [contrôle final d’Eya](../reports/m8/check-m8-final-eya.txt) atteint 29/29 après synchronisation.
- **Bloqué / appris :** réseau à quelques Ko/s : Trivy relancé avec la base en cache (`--skip-db-update`), image distroless construite à partir des wheels déjà présentes en local (Dockerfile commité inchangé), image ESO téléchargée en reprise (`curl -C -`) puis `kind load`. La release Helm `external-secrets` reste marquée `failed` (dépôt du chart injoignable) alors que les trois déploiements tournent.

## S8 — Consolidation des audits d’Ons et d’Eya

Nous avons retenu les rapports v13 correspondant à l’export ONNX et conservé
les résultats v14 d’Eya à part. La variante sous contrainte exclut la colonne
sensible étudiée pendant la prédiction. Le [bilan](../reports/m8/consolidation.md)
décrit les écarts et les contrôles à refaire sur la branche commune.


## 21 décembre 2026 — Validation consolidée du Lab 8

- Auteurs : Ons Elfekih et Eya.
- Branche : `Ons/mlops-improvements`.
- Consolidation des deux implémentations de gouvernance.
- Tests du projet : 84/84 réussis.
- Ruff et formatage : conformes.
- Argo CD staging et production : Synced et Healthy.
- Champion MLflow : v13, seuil de décision 0.3182.
- Cohérence de l'audit Fairlearn et des métadonnées ONNX validée.
- Image Distroless Python 3.12, UID 65532, sans shell ni pip.
- Trivy 0.75.0 : 63 CVE HIGH/CRITICAL pour le Lab 4
  contre 19 pour l'image consolidée, soit une réduction de 69.84 %.
- Aucune CVE CRITICAL détectée dans les deux images.
- External Secrets et RBAC validés.
- Validation finale : 29/29 vérifications réussies.
- Aucun changement des alias du Model Registry.

Preuve : [Validation finale du Lab 8](../reports/m8/consolidated-scan/check-m8.log).

Les résultats historiques d'Ons et Eya sont conservés séparément
des mesures de la version consolidée.

## 30 décembre 2026 — Déploiement cloud de l'API (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** API de scoring en ligne sur Google Cloud Run (`europe-west1`) à partir de l'image 2.1.27 de la CI ; accès public en HTTPS, 2 instances au plus, journal des prédictions désactivé ; alerte de budget à 10 $ par mois. `/health`, `/metadata` (champion v13), `/docs` et `/predict` vérifiés sur l'URL publique.
- **Bloqué / appris :** la première révision ne devenait pas prête : la sonde de démarrage de la console visait le port 8080 alors que l'API écoute sur 8000. Corrigé dans le YAML du service.
- **Prochaine étape :** tester `/docs` depuis un téléphone, poser le QR code sur le poster, supprimer le service après l'évaluation.
