# Rapport de conformité — AI Act et RGPD — `scoring-model` v14

Binôme : Eya Guizani et Ons Elfekih (rapport rédigé par Eya) · Date : 2026-12-20 ·
Système : API de scoring FastAPI (modèle ONNX), servie par l'InferenceService KServe
`scoring-model`, namespace `scoring`, cluster kind `mlops-lab`, déployée par Argo CD
(Application `scoring-prod`).

## 1. Classification du risque

- **Usage pédagogique (situation actuelle)** : prototype de cours, ni mis sur le marché ni
  mis en service pour de vraies décisions. L'AI Act ne s'applique pas aux activités de
  recherche et de développement avant mise sur le marché (art. 2, § 8) : **aucune
  obligation** à ce stade.
- **Usage réel visé (évaluer de vraies demandes de crédit)** : système **à haut risque**.
  L'annexe III, point 5 b, du règlement (UE) 2024/1689 vise les systèmes d'IA destinés à
  évaluer la solvabilité des personnes physiques ou à établir leur score de crédit (à
  l'exception de la détection de fraude financière). Le fournisseur devrait remplir les
  articles 8 à 17 (dont marquage CE et enregistrement dans la base de l'UE, art. 49), et le
  déployeur (la banque) les articles 26 et 27.
- **Échéances à la date du rapport (2026-12-20)** :
  - interdictions (art. 5) : applicables depuis le 2 février 2025 ; aucune pratique
    interdite ici (pas de notation sociale générale, pas de manipulation) ;
  - modèles d'IA à usage général : 2 août 2025 (non concerné) ;
  - transparence (art. 50) : 2 août 2026 (non concerné : pas d'interaction avec un chatbot
    ni de contenu généré) ;
  - systèmes à haut risque de l'annexe III, dont le scoring de crédit : **reportés au 2
    décembre 2027** par le règlement « Digital Omnibus » (UE) 2026/1744, publié au Journal
    officiel le 24 juillet 2026 (2 août 2028 pour l'annexe I).
- **Textes déjà applicables, indépendamment du report** :
  - **RGPD** (règlement (UE) 2016/679), notamment l'article 22 (décision fondée
    exclusivement sur un traitement automatisé produisant des effets juridiques), les
    articles 13 à 15 (information et accès à la « logique sous-jacente ») et l'article 35
    (analyse d'impact) ;
  - **directive (UE) 2023/2225** sur le crédit aux consommateurs, applicable depuis le 20
    novembre 2026 : droit d'obtenir une intervention humaine et une explication en cas
    d'évaluation automatisée de la solvabilité.

## 2. Checklist AI Act

| Obligation (système à haut risque) | Comment le projet y répond | Preuve |
|---|---|---|
| Gestion des risques (art. 9) | Risques identifiés et mesurés : discrimination (Fairlearn par attribut sensible, 3 atténuations chiffrées), sécurité de la chaîne (Trivy, ModelScan), dérive des données (Lab 7). Pas encore de processus continu formalisé ni de registre des risques. | `reports/fairness_baseline.*`, `reports/fairness_mitigated.*`, `reports/trivy_*.txt`, `reports/modelscan_*`, Model Card § 7 et 9 |
| Données et gouvernance des données (art. 10) | Source, licence et version des données tracées (DVC), contrat de données dans `dataset.yaml`, validation Great Expectations (Lab 2), attributs sensibles déclarés et biais examinés ; limites documentées (données de 1973-1975, petits groupes, codage douteux de `personal_status`). | `dataset.yaml`, `dvc.lock`, `gx/`, Model Card § 5 et 6 |
| Documentation technique (art. 11, annexe IV) | Model Card en 11 sections, journaux de bord et ADR du binôme, code, paramètres et métriques versionnés (Git, MLflow). | `model-card/model-card.md`, `docs/`, run MLflow `46508ea5…` |
| Journalisation (art. 12) | Journal des prédictions de l'API et métriques Prometheus (Lab 7), historique MLflow des runs et des promotions, historique Git / Argo CD des déploiements. Conservation et horodatage non garantis sur la durée exigée. | `monitoring/`, `packaging/app/serve.py`, Registry MLflow, `git log k8s/` |
| Transparence (art. 13) | Notice destinée au déployeur : Model Card (usage prévu, usages interdits, métriques par groupe, limites) ; explications locales SHAP rédigées en clair pour chaque décision. | `model-card/model-card.md`, `reports/explanations_local.md`, `reports/shap_*.png` |
| Contrôle humain (art. 14) | Prévu par conception : le score est une aide, l'usage « refus automatique » est interdit dans la Model Card ; les cas proches du seuil sont signalés par le test contrefactuel. **Non implémenté** dans l'API (aucune file de revue humaine). | Model Card § 2 et 9, `reports/explanations_local.md` |
| Exactitude, robustesse, cybersécurité (art. 15) | Exactitude déclarée (ROC AUC 0,803, coût 105, métriques par groupe) ; gate de promotion (ROC AUC ≥ 0,70) ; image distroless non-root sans shell, scans Trivy et ModelScan, modèle servi en ONNX, RBAC minimal, secrets gérés par External Secrets. | Model Card § 4 et 10, `packaging/Dockerfile.distroless`, `k8s/rbac-scoring.yaml`, `k8s/mlflow-creds-source.yaml` |

## 3. Preuves produites

| Fichier | Ce qu'il prouve |
|---|---|
| `reports/trivy_full.txt`, `reports/trivy_critical.txt` | Vulnérabilités de l'image du Lab 4 (`python:3.12-slim`) : 247 au total côté Debian dont 51 HIGH, 0 CRITICAL, plus 6 dans les paquets Python ; une seule HIGH corrigeable aujourd'hui. |
| `reports/trivy_distroless.txt` | L'image durcie `scoring-api:distroless` (base DHI Python 3.12) passe de 51 à 19 CVE HIGH (18 Debian, 1 `setuptools` corrigeable), 0 CRITICAL. |
| `packaging/Dockerfile.distroless` (+ `.dockerignore`) | Image reproductible : Python 3.12, utilisateur `65532:65532`, sans shell ni gestionnaire de paquets, liste blanche des fichiers copiés (aucun secret, aucune donnée). |
| `reports/modelscan_pickle.txt`, `reports/modelscan_pickle.json`, `reports/modelscan_onnx.txt` | Le pickle piégé est détecté (CRITICAL, `posix.system`) ; l'ONNX servi n'exécute aucun code ; codes retour 0 / 1 / 3 interprétés pour la CI. |
| `reports/fairness_baseline.txt`, `.json` | Métriques par groupe pour chaque attribut sensible au seuil réel (0,3182) du champion v14, intervalles de confiance, règle des 4/5, petits groupes signalés. |
| `reports/fairness_mitigated.txt`, `.json` | Trois atténuations comparées (sans l'attribut, ThresholdOptimizer, ExponentiatedGradient) avec leur coût métier, et test de proxy. |
| `reports/shap_summary_bar.png`, `reports/shap_beeswarm.png`, `reports/shap_importance.json` | Importance globale des 20 variables et rang des attributs sensibles. |
| `reports/shap_waterfall_*.png`, `reports/explanations_local.md` | Trois explications individuelles rédigées (refus net, accord net, cas limite) et test contrefactuel sur les attributs sensibles. |
| `model-card/model-card.md` | Documentation complète du modèle (11 sections), usages interdits, décision d'atténuation. |
| `k8s/rbac-scoring.yaml`, `k8s/overlays/prod/kustomization.yaml` | Identité minimale de l'API de prod, déclarée dans Git (Argo CD). |
| `k8s/mlflow-creds-source.yaml` | Identifiants S3 distribués par External Secrets Operator, aucune valeur en clair dans Git. |

## 4. Écarts identifiés

- **Contrôle humain** : aucune revue humaine n'est implémentée dans la chaîne ; l'API
  renvoie une décision directement exploitable. Impossible à prouver automatiquement.
- **Organisation** : pas de comité d'éthique ni de fonction conformité qui valide le choix
  d'atténuation ; pas de système de gestion de la qualité (art. 17).
- **Conservation** : documentation technique à conserver 10 ans (art. 18) et journaux au
  moins 6 mois (art. 19 et 26) : non garanti (cluster local éphémère, MLflow sur stockage
  du cours).
- **Analyses d'impact** : ni AIPD (RGPD art. 35) ni analyse d'impact sur les droits
  fondamentaux (AI Act art. 27) réalisées.
- **Équité mesurée** : les trois attributs sensibles sont sous la règle des 4/5 (ratios
  d'acceptation 0,70, 0,61, 0,61) ; trois groupes ont moins de 30 demandes, rien n'est
  concluant pour eux ; les attributs sensibles sont utilisés comme features et font
  basculer au moins une décision (cas limite, demande 807).
- **Données** : 1 000 demandes de 1973-1975, une seule banque, codage de `personal_status`
  peu fiable : la représentativité exigée par l'art. 10 n'est pas atteinte.
- **Explications** : SHAP décrit le modèle, pas des causes ; les explications ne sont pas
  encore servies par l'API au demandeur.
- **Cybersécurité** : image non signée (pas de Cosign ni de SBOM exigé en CI) ; scan Trivy
  fait avec une base du 2026-11-23 (cache local).

## 5. Recommandations

Pour passer à un usage réel à haut risque :

1. Réaliser l'**AIPD** (RGPD art. 35) et l'**analyse d'impact sur les droits
   fondamentaux** (AI Act art. 27, obligatoire pour les déployeurs d'un système de scoring
   de crédit) avant toute mise en service.
2. **Enregistrer** le système dans la base de données de l'UE (art. 49) et constituer la
   documentation technique de l'annexe IV, conservée 10 ans.
3. Implémenter le **contrôle humain** : revue obligatoire des refus et des cas proches du
   seuil, motifs SHAP fournis à l'analyste et au demandeur, procédure de contestation
   (RGPD art. 22 § 3, directive 2023/2225).
4. Ré-entraîner sur des **données récentes et représentatives**, retirer les attributs
   sensibles des features de production, appliquer une contrainte d'équité in-processing et
   faire valider la décision par un comité risques / conformité.
5. Transformer l'audit en **gate de CI** : `governance/` relancé à chaque nouveau champion,
   échec si le ratio d'acceptation passe sous 0,8 pour un groupe d'au moins 30 demandes,
   Model Card régénérée ; Trivy en `--exit-code 1 --ignore-unfixed --severity CRITICAL`,
   ModelScan en échec sur les codes 1 et 2, image signée (Cosign) avec SBOM.
6. **Surveiller l'équité en production** (taux d'acceptation par groupe exportés dans
   Prometheus, alerte Lab 7) et conserver les journaux au moins 6 mois.
7. Faire un **audit annuel** (ou à chaque changement majeur du modèle ou des données).

## Sources

- Règlement (UE) 2024/1689 (AI Act), texte officiel :
  https://eur-lex.europa.eu/eli/reg/2024/1689/oj — annexe III point 5 b, art. 2, 9 à 15,
  18, 19, 26, 27, 49, 50.
- Règlement « Digital Omnibus » (UE) 2026/1744 (report des obligations à haut risque),
  synthèse de Cooley :
  https://cdp.cooley.com/digital-ai-omnibus-delays-key-deadlines-introduces-new-rules/
- Règlement (UE) 2016/679 (RGPD) : https://eur-lex.europa.eu/eli/reg/2016/679/oj — art.
  13 à 15, 22, 35.
- Directive (UE) 2023/2225 relative aux contrats de crédit aux consommateurs :
  https://eur-lex.europa.eu/eli/dir/2023/2225/oj
- CJUE, 7 décembre 2023, *SCHUFA Holding (Scoring)*, C-634/21 :
  https://curia.europa.eu/juris/liste.jsf?num=C-634/21
- CJUE, 27 février 2025, *Dun & Bradstreet Austria*, C-203/22 :
  https://curia.europa.eu/juris/liste.jsf?num=C-203/22
- Mitchell et al., *Model Cards for Model Reporting*, FAT* 2019 :
  https://arxiv.org/abs/1810.03993
- Grömping, U. (2019). *South German Credit Data: Correcting a Widely Used Data Set*
  (UCI 522) : https://archive.ics.uci.edu/dataset/522/south+german+credit
