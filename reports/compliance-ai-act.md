# Rapport de conformité — AI Act et RGPD — scoring-model v13

Binôme : Ons El Fekih et Eya

Date : 18 décembre 2026

Système : API de scoring de crédit, FastAPI, ONNX, KServe.

Namespace : scoring.

Audit réalisé sur `Ons/m8-governance`. Le [bilan du binôme](m8/consolidation.md)
distingue les contrôles de chaque environnement.

Statut : audit de gouvernance d'un prototype pédagogique.
Ce document ne constitue pas une certification de conformité.

## 1. Classification du risque

### Usage pédagogique

Le projet expérimente le cycle de vie MLOps sur le dataset
German Credit dans un environnement de laboratoire.

Il ne prend aucune décision de crédit réelle et n'est pas
commercialisé comme système de scoring bancaire.

Les obligations applicables à un système commercial à haut
risque ne sont donc pas revendiquées comme remplies.
Les conditions d'application du règlement restent à examiner
selon son article 2 et le contexte réel d'utilisation.

### Usage bancaire réel

Dans le champ d'application européen, un système destiné
à évaluer la solvabilité des personnes physiques ou à établir
leur score de crédit relève de l'annexe III, point 5(b),
du règlement (UE) 2024/1689.

Le système serait classé à haut risque pour cet usage.

L'exception concernant la détection de fraude financière
ne correspond pas à la finalité du projet.

### Calendrier réglementaire

Le règlement (UE) 2026/1744, Digital Omnibus on AI,
modifie le calendrier de l'AI Act.

Les exigences concernées du chapitre III pour les systèmes
à haut risque de l'annexe III s'appliquent à partir
du 2 décembre 2027.

Le RGPD reste applicable indépendamment de ce report,
lorsque le traitement relève de son champ d'application.

L'article 22 du RGPD encadre les décisions exclusivement
automatisées ayant des effets juridiques ou similaires.

Les exceptions prévues par cet article sont soumises
à des conditions et garanties.

La directive (UE) 2023/2225 prévoit, dans son article 18,
un droit à l'intervention humaine pour certaines évaluations
automatisées de solvabilité.

Les mesures nationales de transposition doivent être
appliquées à partir du 20 novembre 2026.

## 2. Checklist AI Act

| Obligation | Contribution du projet | Preuve | État |
|---|---|---|---|
| Gestion des risques — art. 9 | Analyse des biais, des erreurs et des risques de sécurité | Model Card et rapports Fairlearn | Partiel |
| Gouvernance des données — art. 10 | Versionnement DVC, validation des données, analyse des disparités | dataset.yaml, DVC, rapports Fairlearn | Partiel |
| Documentation technique — art. 11 | Documentation du modèle, paramètres, versions et métriques | model-card/model-card.md, MLflow | Partiel |
| Journalisation — art. 12 | Suivi des exécutions et monitoring des services | MLflow, rapports du Lab 7, Prometheus | Partiel |
| Transparence — art. 13 | Explications SHAP globales et individuelles, limites documentées | Rapports SHAP et Model Card | Partiel |
| Contrôle humain — art. 14 | Validation du modèle avant promotion et possibilité de rollback | GitOps et Model Card | Partiel |
| Exactitude, robustesse et cybersécurité — art. 15 | Évaluation du modèle, analyse de dérive, Trivy, ModelScan, RBAC et ESO | Rapports d'audit et manifests Kubernetes | Partiel |

Les preuves produites démontrent la mise en œuvre de contrôles
techniques dans le laboratoire.

Elles ne démontrent pas une conformité réglementaire complète.

## 3. Preuves produites

### Sécurité des images Docker

- trivy_critical.txt
- trivy_distroless.txt
- trivy_distroless_fixable.txt
- ../packaging/Dockerfile.distroless

Le nombre de vulnérabilités HIGH passe de 61 à 17,
soit une réduction de 72,13 %.

Aucune vulnérabilité CRITICAL n'est détectée dans ces scans.

Le scan final ne détecte aucune vulnérabilité HIGH
disposant d'un correctif.

L'image durcie fonctionne sans shell avec un utilisateur
non-root. Pip a été retiré du venv du runtime.

Les prédictions sur la demande de référence sont identiques
avant et après durcissement.

### Sécurité des artefacts

- modelscan_pickle.txt
- modelscan_onnx.txt
- skops_audit.txt

ModelScan détecte une anomalie CRITICAL dans le pickle
de démonstration.

Le format ONNX est ignoré par ModelScan.
Il ne peut donc pas être déclaré sûr sur cette seule base.

Le modèle MLflow champion utilise le format Skops.

### Performances du modèle

Source : m8/model-card-metrics.json.

| Indicateur | Résultat |
|---|---:|
| Version du champion | 13 |
| Nombre de demandes de test | 200 |
| Seuil de décision | 0,3182 |
| ROC AUC | 0,8026 |
| Recall | 86,67 % |
| Precision | 44,44 % |
| Accuracy | 63,50 % |
| F1-score | 0,5876 |
| Coût métier | 105 |
| Coût si tout est refusé | 140 |
| Coût si tout est accepté | 300 |

Ces métriques proviennent du jeu de test du Lab 8.

Le coût métier est exprimé en unités de la matrice
de coûts et non en monnaie.

### Équité

- fairness_baseline.json
- fairness_baseline.txt
- fairness_mitigated.json
- fairness_mitigated.txt

| Attribut | Écart DP | Ratio d'acceptation | Écart EO |
|---|---:|---:|---:|
| age | 0,133 | 0,698 | 0,042 |
| personal_status | 0,188 | 0,611 | 0,333 |
| foreign_worker | 0,259 | 0,611 | 0,274 |

Les ratios sont inférieurs à la référence de 0,80.
Cette référence constitue un indicateur d'audit et non
un seuil de conformité juridique universel.

Les tests de proxy montrent que les informations liées
aux attributs sensibles peuvent rester présentes après
leur retrait.

Pour age, ExponentiatedGradient améliore le ratio
d'acceptation à 0,873 avec un coût de 113.
L'écart Equalized Odds augmente toutefois à 0,108.

Aucune stratégie d'atténuation n'a été déployée.

### Explicabilité

- shap_summary_bar.png
- shap_beeswarm.png
- shap_waterfall_refus_net.png
- shap_waterfall_acceptation_nette.png
- shap_waterfall_cas_limite.png
- explanations_local.md
- shap_importance.json

SHAP identifie checking_status comme la variable
la plus influente.

personal_status occupe le rang 6 sur 20 variables.

Le cas limite 807 montre qu'une modification individuelle
de certains attributs sensibles peut inverser la décision.

Ces résultats décrivent le comportement du modèle.
Ils ne démontrent pas une relation causale.

### Documentation du modèle

- ../model-card/model-card.md

La Model Card rassemble les caractéristiques, les métriques,
les usages interdits, les biais, les limites et les contrôles
de sécurité du champion v13.

### RBAC Kubernetes

- ../k8s/rbac-scoring.yaml
- ../k8s/overlays/prod/kustomization.yaml

Le ServiceAccount scoring-sa dispose d'une permission
de lecture limitée au Secret s3-credentials dans scoring.

Le montage automatique du token est désactivé dans
la configuration du ServiceAccount.

Les tests RBAC et les cinq tests Pytest Kubernetes
ont réussi.

Le rendu Kustomize référence scoring-sa.
Son utilisation effective par le pod de production
est validée le 18 décembre 2026.

Lors du contrôle du 18 décembre, Argo CD indiquait Synced et Healthy pour
scoring-prod sur la branche Ons/m8-governance.

L'InferenceService scoring-model utilise scoring-sa.
Le pod est Running et ne possède aucun volume de jeton Kubernetes.

Le contrôle automatique du Lab 8 valide 29 vérifications sur 29.

Preuves :

- [Déploiement RBAC](m8/screenshots/rbac-production-validation.png)
- [Contrôle du jeton Kubernetes](m8/screenshots/rbac-token-validation.png)
- [Validation automatique](m8/check-m8-final.txt)

Cette validation technique ne constitue pas une certification
de conformité réglementaire.

### Gestion des secrets

- ../k8s/mlflow-creds-source.yaml

External Secrets Operator v2.11.0 est installé.

Le SecretStore course-secrets utilise le namespace storage
comme source de vérité pour les identifiants S3.

L'identité eso-s3-reader ne peut lire que le Secret autorisé,
selon les tests effectués.

Le Secret de destination est synchronisé toutes les minutes.

Le test de suppression et de recréation automatique
a réussi avec un nouvel UID.

Les deux clés restaurées correspondent aux clés source.

Le Secret source est resté intact.
Les deux services KServe sont restés Ready lors des
vérifications avant et après le test.

Aucune valeur secrète n'est intégrée au manifeste ESO.

## 4. Écarts identifiés

### Limites des données

- Dataset historique et représentativité actuelle non démontrée.
- Jeu de test limité à 200 demandes.
- Seulement six observations pour foreign_worker=no.
- Certains groupes de personal_status ont moins de 30 observations.
- Qualité et interprétation des attributs sensibles limitées.
- Provenance exacte du lot de réentraînement v13 à approfondir.

### Limites du modèle

- Disparités observées sur trois attributs sensibles.
- Compromis entre équité et coût métier non résolu.
- Calibration sur une population contemporaine non démontrée.
- Absence de validation externe indépendante.
- Aucune mitigation promue en production.

### Limites organisationnelles

- Absence de procédure formelle de traitement des contestations.
- Absence de supervision bancaire humaine opérationnelle.
- Absence d'évaluation indépendante des risques éthiques.
- Absence d'analyse d'impact relative à la protection des données.
- Absence d'analyse d'impact sur les droits fondamentaux.
- Politique de conservation documentaire sur dix ans non démontrée.
- Évaluation de conformité et enregistrement européen non réalisés.

Les mécanismes GitOps, SHAP et MLflow ne remplacent pas
les obligations humaines, juridiques ou organisationnelles.

## 5. Recommandations

Avant tout usage réel de scoring bancaire dans l'Union européenne :

1. Déterminer le périmètre réglementaire et les responsabilités
   du fournisseur et du déployeur.

2. Collecter des données représentatives et documenter
   leur provenance, leur qualité et leur base juridique.

3. Réaliser une AIPD lorsque les conditions de l'article 35
   du RGPD sont remplies.

4. Réaliser l'analyse d'impact sur les droits fondamentaux
   prévue par l'article 27 de l'AI Act avant le déploiement
   d'un système de scoring de crédit concerné.

5. Mettre en place une supervision humaine effective,
   avec possibilité de réexaminer les décisions.

6. Informer les demandeurs et prévoir un mécanisme
   de contestation adapté aux textes applicables.

7. Réévaluer les attributs sensibles et les variables proxy.

8. Valider les stratégies d'atténuation sur des données
   indépendantes, avant toute promotion.

9. Compléter la documentation technique conformément
   aux exigences applicables et organiser sa conservation.

10. Réaliser les procédures d'évaluation de conformité
    et d'enregistrement européen prévues pour le système.

11. Mettre en place un suivi des performances, des biais,
    des incidents et des dérives après déploiement.

12. Prévoir un audit périodique, notamment annuel,
    comme mesure interne de gouvernance.

13. Vérifier les obligations nationales applicables
    avant toute utilisation bancaire effective.

### Décision de gouvernance

Le champion v13 est conservé uniquement comme modèle
de référence du laboratoire MLOps.

Son utilisation pour des décisions réelles de crédit
n'est pas autorisée dans le cadre du projet.

Les résultats constituent des preuves d'audit technique
et non une déclaration de conformité réglementaire.

## Sources

Sources consultées le 18 décembre 2026.

1. Règlement (UE) 2024/1689 — AI Act.
   Articles 2, 6, 9 à 15, 18, 27, 49 et annexe III.
   https://eur-lex.europa.eu/eli/reg/2024/1689/oj

2. Règlement (UE) 2026/1744 — Digital Omnibus on AI.
   Modification de l'article 113 de l'AI Act.
   https://eur-lex.europa.eu/eli/reg/2026/1744/oj

3. Règlement (UE) 2016/679 — RGPD.
   Articles 22 et 35.
   https://eur-lex.europa.eu/eli/reg/2016/679/oj

4. Directive (UE) 2023/2225 relative aux crédits
   aux consommateurs. Articles 18 et 48.
   https://eur-lex.europa.eu/eli/dir/2023/2225/oj

5. Hofmann, H. (1994). Statlog German Credit Data.
   UCI Machine Learning Repository.
   https://doi.org/10.24432/C5NC77
