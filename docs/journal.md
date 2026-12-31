# Journal de bord du binôme

**Binôme :** Ons ELFEKIH (@OnsElfekih) et Eya Guizani (@Eya0519)

**Repo :** https://github.com/OnsElfekih/mlops-cours-2026

**Organisation :** Option A — dépôt commun, clusters individuels.

**Dataset :** german-credit

**Extensions :** Ons → ext/hpo ; Eya → ext/drift-predictions.

Les entrées historiques sont reconstituées à partir des commits,
des pull requests et des rapports conservés dans le dépôt.

## S1 — 2026-10-15 — Lab 0 : installation

- Pilote : Ons.
- Installation de l'environnement MLOps et tests de fonctionnement.
- Preuve : commit ac2c294.
- Suite : versionnement des données et des modèles.

## S2 — 2026-10-18 — Lab 1 : versionnement

- Pilote : Ons.
- Pipeline DVC, stockage SeaweedFS/S3, entraînement et suivi MLflow.
- Recherche d'hyperparamètres sur 22 runs et promotion par alias.
- Preuves : commits 579771a, 0ef8a9e et 140e551.

## S3 — 2026-10-23 — Lab 2 : orchestration

- Pilote : Ons.
- Mise en place des pipelines Kubeflow et Airflow.
- Finalisation de la validation Airflow.
- Preuves : commits c9667e8 et 934514c.

## S4 — 2026-10-28 — Intégration du Lab 0

- Contributions : Ons et Eya.
- Intégration des travaux d'installation dans le dépôt commun.
- Preuves : PR #3 et PR #6.
- Suite : consolidation des pipelines.

## S5 — 2026-11-09 — Lab 3 : validation

- Pilote : Ons.
- Contrat Great Expectations, détection de drift et tests comportementaux.
- Intégration des contrôles dans Kubeflow et Airflow.
- Preuves : commits d643e12 et b45f9f1.

## S6 — 2026-11-23 — Labs 3 et 4 : consolidation et packaging

- Contributions : Ons et Eya.
- Consolidation des gates, export ONNX, API FastAPI et images Docker.
- Benchmarks de latence, tests de charge et scans de sécurité.
- Preuves : PR #14 et PR #16.

## S7 — 2026-11-30 — Lab 5 : serving

- Contributions : Ons et Eya.
- Déploiement KServe, autoscaling, canary et benchmarks.
- Correction de l'intégration prématurée des branches.
- Preuves : PR #19 et PR #20.

## S8 — 2026-12-07 — Lab 6 : CI/CD/CT et GitOps

- Contributions : Ons et Eya.
- GitHub Actions, Argo CD, réentraînement continu et promotion canary.
- Export du champion v13 et archivage du modèle v14.
- Preuves : PR #21, #23 et #24.

## S9 — 2026-12-18 — Lab 7 : observabilité

- Contributions : Ons et Eya.
- Instrumentation Prometheus, Grafana, Evidently et alertes.
- Consolidation du monitoring et documentation du scale-to-zero.
- Preuve : PR #32.

## S10 — 2026-12-20 — Extension Optuna HPO

- Pilote : Ons.
- Optimisation distribuée avec Optuna, Kubeflow et suivi MLflow.
- Benchmark du candidat et conservation du champion de référence.
- Preuve : PR #33 et docs/rapport-hpo.md.

## S11 — 2026-12-20 — Extension drift-predictions (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** Lab 7 revérifié sur `main` (15/15) ; extension drift-predictions : identifiant de prédiction dans l'API, CronJob (archive S3, PSI des scores, taux de refus, vérité terrain différée, coût métier), deux alertes + runbooks, dashboard Grafana, ADR-0002, 16 tests, `verify.sh` 11/11.
- **Bloqué / appris :** build de l'image du job très lent (PyPI) ; `check-m7` a besoin de trafic récent avec l'en-tête `Host` de l'InferenceService.
- **Prochaine étape :** relecture de la PR par @OnsElfekih ; déployer la nouvelle image de l'API pour que le job voie les identifiants en production.

## S12 — 2026-12-20 — Lab 8 : audit de gouvernance (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** Trivy de l'image du Lab 4 (51 CVE HIGH) puis image durcie `scoring-api:distroless` (DHI Python 3.12, non-root, sans shell : 19 HIGH, 0 CRITICAL) ; ModelScan (pickle piégé CRITICAL, ONNX ignoré, skops `numpy.dtype`) ; Fairlearn et atténuations pour `age`, `personal_status`, `foreign_worker` sur le champion v14 ; SHAP global + 3 explications locales ; Model Card (11 sections) et rapport AI Act / RGPD ; RBAC `scoring-sa` (overlay prod) et External Secrets pour `s3-credentials`. Premier contrôle à 28/29. Le [contrôle final d’Eya](../reports/m8/check-m8-final-eya.txt) atteint 29/29 après synchronisation.
- **Bloqué / appris :** réseau à quelques Ko/s : Trivy relancé avec la base en cache (`--skip-db-update`), image distroless construite à partir des wheels déjà présentes en local (Dockerfile commité inchangé), image ESO téléchargée en reprise (`curl -C -`) puis `kind load`. La release Helm `external-secrets` reste marquée `failed` (dépôt du chart injoignable) alors que les trois déploiements tournent.

## S13 — 2026-12-21 — Consolidation des audits

Nous avons retenu les rapports v13 correspondant à l’export ONNX et conservé
les résultats v14 d’Eya à part. La variante sous contrainte exclut la colonne
sensible étudiée pendant la prédiction. Le [bilan](../reports/m8/consolidation.md)
décrit les écarts et les contrôles à refaire sur la branche commune.


## S14 — 2026-12-21 — Validation consolidée du Lab 8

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

## S15 — 2026-12-22 — Lab 9 : RAG

- Contributions : Ons et Eya.
- Pipeline RAG avec évaluation, monitoring et mécanismes de protection.
- Intégration des deux implémentations dans main.
- Preuve : PR #40.

## S16 — 2026-12-30 — Déploiement cloud de l'API (Eya)

- **Pilote / copilote :** @Eya0519
- **Fait :** API de scoring en ligne sur Google Cloud Run (`europe-west1`) à partir de l'image 2.1.27 de la CI ; accès public en HTTPS, 2 instances au plus, journal des prédictions désactivé ; alerte de budget à 10 $ par mois. `/health`, `/metadata` (champion v13), `/docs` et `/predict` vérifiés sur l'URL publique.
- **Bloqué / appris :** la première révision ne devenait pas prête : la sonde de démarrage de la console visait le port 8080 alors que l'API écoute sur 8000. Corrigé dans le YAML du service.
- **Prochaine étape :** tester `/docs` depuis un téléphone, poser le QR code sur le poster, supprimer le service après l'évaluation.

## S17 — 2026-12-31 — Lab 10 : validation cloud et diagnostic

- Pilote : Ons.
- Vérification de health, metadata et predict sur Cloud Run, dont un test depuis un téléphone.
- Fusion de la PR #41 et création de la branche Ons/m10-capstone.
- Pré-contrôle hors cluster : 7/18 ; accès Kubernetes bloqué par un certificat TLS pas encore valide.
- Suite : finalisation des livrables et validation du socle.

## S18 — 2026-12-31 — Revalidation du socle et documentation Capstone

- Pilote : @OnsElfekih.
- Branche : Ons/m10-capstone.
- Revalidation des Labs 0 à 8 : 168/168 contrôles.
- Lab 9 : résultats historiques Ons et Eya, 17/17 chacun.
- Correction de l'évaluation de santé KServe dans Argo CD.
- Applications staging et production Synced et Healthy.
- CI scoring sur la branche Capstone : success.
- Tests automatisés : 84/84.
- Monitoring : 5979 requêtes, aucune erreur.
- Drift : 0/20 variables au-dessus du seuil PSI de 0.25.
- Gouvernance : 29/29 contrôles.
- README enrichi avec les contributions des deux membres.
- Métriques du champion v13 vérifiées directement dans MLflow.
- Rédaction rétrospective d'un ADR sur le choix ONNX.
- Pré-contrôle documentaire J2 : 12/15.
- Extensions fusionnées et approuvées : PR #33 et #35.
- Avertissement credit_risk analysé : le code d'export
  utilise cfg.target pour générer les métadonnées JSON.
- Suite : relecture des ADR, reconstitution des jalons Git,
  validation des extensions et préparation des livrables finaux.
