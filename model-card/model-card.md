# Model Card — `scoring-model` v14 (aide à l'évaluation du risque de défaut d'une demande de crédit)

Binôme : Eya Guizani et Ons Elfekih (audit rédigé par Eya) · Dataset : `german-credit` ·
Date : 2026-12-20 · Statut : prototype pédagogique (cours MLOps), non mis sur le marché.

> Format : Mitchell et al., *Model Cards for Model Reporting* (FAT* 2019), sections 1 à 9,
> complétées par la sécurité de la chaîne (section 10) et le cadre réglementaire (section 11).
> Les chiffres viennent des rapports de ce dépôt : `reports/fairness_baseline.json`,
> `reports/fairness_mitigated.json`, `reports/shap_importance.json`, et d'une évaluation du
> champion v14 sur le jeu de test (mêmes données, même seuil que `src/evaluate.py`).

## 1. Détails du modèle

- **Nom / version** : `scoring-model`, version **14** du Registry MLflow, alias `@champion`
  au 2026-12-20 ; run MLflow `46508ea5f6e143748bf6dfd11d90a8a6`
  (`logistic_regression-C=0.1-class_weight=balanced`).
- **Type** : Pipeline scikit-learn. Prétraitement (`ColumnTransformer` construit depuis
  `dataset.yaml`) : 7 variables numériques (imputation médiane + standardisation) et 13
  catégorielles (imputation modale + one-hot, 61 colonnes en sortie), puis
  `LogisticRegression(C=0.1, class_weight="balanced", max_iter=1000, random_state=42)`.
- **Sortie et décision** : P(`credit_risk = bad`), la probabilité que le demandeur soit un
  mauvais payeur. La demande est **refusée** si P(bad) ≥ **0,3182** (`decision_threshold`
  loggé dans le run). Ce seuil minimise le coût métier de `dataset.yaml` (un faux négatif,
  crédit accordé à un mauvais payeur, coûte 5 ; un faux positif, bon payeur refusé, coûte 1),
  d'où un seuil bien inférieur à 0,5.
- **Artefacts** : modèle sérialisé en **skops** dans le Registry (seul type hors liste de
  confiance : `numpy.dtype`, autorisé par `SKOPS_TRUSTED_TYPES`) ; export **ONNX**
  (`packaging/model/model.onnx`) servi par l'API FastAPI `packaging/app/serve.py`, image
  `scoring-api` (Lab 4), version durcie `scoring-api:distroless` (Lab 8), déployée par
  l'InferenceService KServe `scoring-model` (namespace `scoring`).
- **Traçabilité** : données et pipeline versionnés par DVC (`dvc.yaml`, `dvc.lock`,
  `params.yaml`) ; paramètres, métriques et artefacts dans MLflow ; code et manifests dans
  Git ; déploiement par GitOps (Argo CD, overlay `k8s/overlays/prod`).
- **Auteurs / contact / licence / citation des données** : binôme Eya Guizani et Ons
  Elfekih, dépôt `OnsElfekih/mlops-cours-2026`. Données : Hofmann, H. (1994). *Statlog
  (German Credit Data)*. UCI Machine Learning Repository, https://doi.org/10.24432/C5NC77,
  licence CC BY 4.0.

## 2. Usage prévu

- **Usage primaire** : support pédagogique d'une chaîne MLOps complète, et démonstration
  d'un outil d'**aide** à l'analyse d'une demande de crédit à la consommation : le score
  et ses motifs (SHAP) sont présentés à un analyste crédit qui prend la décision.
- **Utilisateurs visés** : étudiants et enseignants du cours ; dans un scénario réel, des
  analystes crédit formés à lire un score et ses limites, jamais le demandeur seul.
- **Usages interdits (hors périmètre)** :
  - **refuser automatiquement** une demande sur la seule base du score, sans examen humain
    (RGPD art. 22, arrêt SCHUFA C-634/21) ;
  - fixer le **taux d'intérêt, le plafond ou la durée** d'un crédit à partir du score : le
    modèle n'a été ni entraîné ni évalué pour cela ;
  - appliquer le modèle à **une autre population** : autre pays, autre époque (les données
    datent de 1973-1975, en Deutsche Mark), crédit immobilier ou professionnel ;
  - utiliser les attributs sensibles (`age`, `personal_status`, `foreign_worker`) ou le
    score pour **cibler, exclure ou démarcher** un groupe de personnes ;
  - réutiliser le modèle pour l'**assurance**, la **location de logement**, l'**emploi** ou
    toute autre décision sur des personnes physiques.

## 3. Facteurs

- **Attributs sensibles** (section `sensitive` de dataset.yaml) : `age` (découpé en
  `<25` / `>=25`), `personal_status` (combinaison sexe / situation familiale, 4 modalités
  présentes) et `foreign_worker` (`yes` / `no`).
- **Le modèle les utilise-t-il directement ?** **Oui** : les trois colonnes font partie des
  features du socle. SHAP les classe 6e (`personal_status`), 16e (`foreign_worker`) et 17e
  (`age`) sur 20 variables.
- **Proxies** (test de proxy de `governance/fairness_mitigation.py`, régression logistique
  en validation croisée 5 plis, sans la colonne testée) : l'âge se devine avec une AUC de
  **0,77** (variables les plus révélatrices : `housing` 0,69, `personal_status` 0,67,
  `employment` 0,63) ; `personal_status` avec une AUC de **0,71** (`age` 0,64, `housing`
  0,61, `employment` 0,61) ; `foreign_worker` avec une AUC de **0,78** (`duration` 0,77,
  `property_magnitude` 0,67, `purpose` 0,67). Retirer une colonne sensible ne retire donc
  pas l'information qu'elle porte.
- **Facteurs d'environnement** : données historiques d'une seule banque allemande (1973-1975),
  monnaie (DM) et produits de crédit de l'époque ; la population, les règles d'octroi et le
  contexte économique actuels sont différents (dérive surveillée au Lab 7).

## 4. Métriques

### Performance globale (jeu de test, seuil 0,3182)

| Métrique | Champion v14 | Tout refuser | Tout accepter |
|---|---|---|---|
| ROC AUC | 0,803 | 0,5 | 0,5 |
| Average precision | 0,624 | 0,30 | 0,30 |
| Rappel (mauvais payeurs refusés) | 0,867 | 1,0 | 0,0 |
| Précision | 0,444 | 0,30 | — |
| F1 | 0,588 | 0,46 | 0,0 |
| Accuracy | 0,635 | 0,30 | 0,70 |
| Taux de refus | 58,5 % | 100 % | 0 % |
| Coût métier (5 × FN + 1 × FP) | **105** | 140 | 300 |

Matrice de confusion (200 demandes) : 75 vrais négatifs, 65 faux positifs (bons payeurs
refusés), 8 faux négatifs (mauvais payeurs acceptés), 52 vrais positifs. Le modèle est
réglé pour protéger la banque (rappel élevé), au prix de nombreux refus de bons payeurs.

### Performance par groupe

Générées par la commande de l'étape 6.2 depuis `reports/fairness_baseline.json` (modèle
v14, seuil 0,3182).

#### age

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49% | 69% [55% ; 83%] | 89% | 50% | 0.51 |
| >=25 | 161 | 25% | 56% [47% ; 63%] | 85% | 46% | 0.53 |

#### personal_status

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33% | 70% [57% ; 80%] | 95% | 59% | 0.48 |
| male div/sep | 9 | 33% | 67% [33% ; 100%] | 100% | 50% | 0.33 |
| male mar/wid | 12 | 25% | 58% [25% ; 88%] | 67% | 56% | 0.83 |
| male single | 118 | 29% | 52% [42% ; 60%] | 82% | 39% | 0.53 |

#### foreign_worker

| Groupe | n | Défaut réel | Refus [IC 95 %] | TPR | FPR | Coût/demande |
|---|---|---|---|---|---|---|
| no | 6 | 17% | 33% [0% ; 84%] | 100% | 20% | 0.17 |
| yes | 194 | 30% | 59% [51% ; 66%] | 86% | 47% | 0.54 |

### Indicateurs d'équité

Classe positive = `bad` : pour Fairlearn, « sélectionner » = refuser. Le ratio
d'acceptation (règle des 4/5) est calculé sur les taux d'acceptation.

| Attribut | Écart de parité (refus) | Ratio d'acceptation (4/5) | Écart equalized odds | Écart de FPR | Groupes < 30 |
|---|---|---|---|---|---|
| `age` | 0,133 | **0,698** (< 0,8) | 0,042 | 0,042 | aucun |
| `personal_status` | 0,188 | **0,611** (< 0,8) | 0,333 | 0,193 | `male div/sep` (9), `male mar/wid` (12) |
| `foreign_worker` | 0,259 | **0,611** (< 0,8) | 0,274 | 0,274 | `no` (6) |

## 5. Données d'évaluation

- **Taille** : 200 demandes (20 % du jeu), dont 60 mauvais payeurs (30 %).
- **Tirage** : découpage aléatoire **stratifié** sur la cible (`split.test_size: 0.2`,
  `random_state: 42`), fait une fois par `src/prepare.py` et versionné par DVC ; le jeu de
  test n'a servi ni à l'entraînement ni au choix du seuil.
- **Effectifs par groupe** : `age` <25 : 39, >=25 : 161 ; `personal_status` female
  div/dep/mar : 61, male div/sep : 9, male mar/wid : 12, male single : 118 ;
  `foreign_worker` no : 6, yes : 194.
- **Limites statistiques** : trois groupes ont moins de 30 demandes ; leurs taux ont des
  intervalles de confiance très larges (jusqu'à [0 % ; 84 %] pour `foreign_worker = no`) :
  **aucune conclusion** n'est possible pour eux. Absence de preuve n'est pas preuve
  d'absence : c'est un écart documenté (section 9). Pas de groupe féminin célibataire ni de
  croisement des attributs (intersectionnalité) mesurable à cette taille.

## 6. Données d'entraînement

- **Source** : Statlog German Credit (UCI, Hofmann 1994), licence CC BY 4.0, téléchargée par
  `src/download.py` et versionnée par DVC.
- **Période** : demandes de crédit d'une banque allemande de 1973 à 1975.
- **Taille** : 1 000 demandes au total, 800 pour l'entraînement (30 % de mauvais payeurs),
  20 variables explicatives (7 numériques, 13 catégorielles).
- **Représentativité** : une seule banque, une seule époque, un échantillon dont la
  proportion de mauvais payeurs (30 %) a été fixée par construction et ne reflète pas un
  portefeuille réel ; 96 % de travailleurs étrangers (`foreign_worker = yes`), seulement
  20 % de moins de 25 ans, aucune femme célibataire identifiable.
- **Qualité des attributs sensibles** : la documentation du jeu corrigé « South German
  Credit » (UCI 522, Grömping 2019) signale des erreurs de codage de la Statlog : le sexe ne
  peut pas être retrouvé de façon fiable à partir de `personal_status`, dont les libellés
  `male …` / `female …` sont peut-être faux. Les mesures sur cet attribut sont donc
  indicatives. Les données ont été validées (schéma, domaines) par Great Expectations
  (Lab 2), ce qui ne détecte pas ce type d'erreur sémantique.

## 7. Analyse quantitative

**Disparités** (`reports/fairness_baseline.txt`) :

- **Âge** : les moins de 25 ans sont refusés à 69 % contre 56 % (ratio d'acceptation 0,70,
  sous la règle des 4/5). Une grande partie de l'écart suit le risque réel (49 % de mauvais
  payeurs contre 25 %) : à risque égal, les erreurs sont proches (FPR 50 % contre 46 %,
  écart equalized odds 0,042). C'est le seul attribut où les deux groupes sont assez grands
  pour conclure.
- **Statut personnel** : le groupe `female div/dep/mar` (61 demandes) est le plus refusé
  (70 % contre 52 % pour `male single`) et ses bons payeurs sont plus souvent refusés à tort
  (FPR 59 % contre 39 %). Les deux autres groupes (9 et 12 personnes) ne permettent pas de
  conclure. À lire avec la réserve sur le codage de cet attribut (section 6).
- **Travailleur étranger** : 6 personnes dans le groupe `no` : rien n'est mesurable,
  l'écart apparent (33 % contre 59 % de refus) est dans le bruit.

**Atténuation** (`reports/fairness_mitigated.txt`, attribut `age`) :

| Stratégie | Coût | Δ coût | Écart de parité | Ratio d'acceptation | Écart EO | Attribut en production |
|---|---|---|---|---|---|---|
| Champion | 105 | — | 0,133 | 0,70 | 0,042 | oui |
| Sans la colonne `age` | 111 | +5,7 % | 0,154 | 0,60 | 0,094 | non |
| ThresholdOptimizer, objectif accuracy | 248 | +136,2 % | 0,040 | 0,96 | 0,037 | oui |
| ThresholdOptimizer, objectif coût | 120 | +14,3 % | 0,013 | 0,97 | 0,117 | oui |
| ExponentiatedGradient, objectif coût | 116 | +10,5 % | 0,065 | 0,83 | 0,118 | non |

Pour `personal_status` : sans la colonne 119 (+13,3 %, EO 0,389), ThresholdOptimizer coût
100 (−4,8 %, EO 0,333 inchangé), ExponentiatedGradient 118 (+12,4 %, parité 0,140, EO
0,333). Pour `foreign_worker` : sans la colonne 107 (+1,9 %, ratio 0,74), ThresholdOptimizer
coût 103 (−1,9 %, ratio 0,85), ExponentiatedGradient 110 (+4,8 %, ratio 0,71) ; sur 6
personnes, ces écarts ne sont pas significatifs.

- **Retirer la colonne ne suffit pas** : pour l'âge, l'écart de parité augmente (0,133 →
  0,154) et l'écart equalized odds double ; le test de proxy l'explique (AUC 0,77).
- **ThresholdOptimizer sur l'accuracy est un piège** : il ne refuse plus que 7 % des
  demandes et le coût métier fait plus que doubler.
- **ThresholdOptimizer sur le coût** égalise les taux d'acceptation (ratio 0,97) pour
  +14,3 %, mais en appliquant un seuil différent selon l'âge : un traitement explicitement
  différencié, difficilement défendable pour un crédit en Europe.
- **ExponentiatedGradient** n'utilise pas l'âge en production et passe la règle des 4/5
  (ratio 0,83) pour +10,5 %, mais ses décisions sont tirées au sort entre plusieurs modèles
  et l'écart equalized odds mesuré en test (0,118) est moins bon que celui du champion.
- **Décision** : **pas de mitigation déployée** dans ce prototype. Le champion a déjà le
  meilleur écart equalized odds sur l'âge (0,042) et le coût le plus bas ; l'écart de taux
  de refus suit surtout le risque réel. Recommandation pour un usage réel : ré-entraînement
  sous contrainte (in-processing, sans attribut sensible en production), validé sur un jeu
  de données plus grand et récent, et décision formalisée par un comité risques /
  conformité.

**SHAP** (`reports/shap_importance.json`, `LinearExplainer`, contributions en log-odds) :
les variables les plus influentes sont `checking_status` (0,534), `savings_status` (0,278),
`installment_commitment` (0,253), `credit_history` (0,247) et `purpose` (0,230).
**`personal_status`, attribut sensible, est 6e sur 20** (0,229) ; `foreign_worker` 16e
(0,042) et `age` 17e (0,037). Cas locaux (`reports/explanations_local.md`) :

- refus le plus net (demande 230, P = 0,884) : `checking_status = <0`,
  `other_payment_plans = bank`, `property_magnitude = no known property` ; aucun attribut
  sensible ne fait basculer la décision ;
- acceptation la plus nette (demande 160, P = 0,032) : pas de compte courant, mensualité
  faible, pas d'épargne connue ; aucune bascule ;
- **cas limite** (demande 807, P = 0,318, accordée de justesse) : le premier facteur
  favorable est `foreign_worker = no` (−0,52) ; changer **un seul** attribut sensible
  (`age → <25`, `personal_status → female div/dep/mar` ou `male div/sep`,
  `foreign_worker → yes`) ferait refuser le crédit. C'est un traitement différencié direct,
  qui justifie l'examen humain systématique des cas proches du seuil.

## 8. Considérations éthiques

- **Biais historiques** : les données reflètent les pratiques d'octroi d'une banque des
  années 1970 ; les étiquettes « bon / mauvais payeur » n'existent que pour les crédits
  accordés à l'époque (biais de sélection), et peuvent encoder des discriminations passées
  envers les femmes, les jeunes ou les étrangers.
- **Discrimination directe** : le modèle utilise l'âge, le statut personnel (lié au sexe
  et à la situation familiale) et la nationalité comme variables d'entrée ; le test
  contrefactuel montre qu'ils peuvent à eux seuls faire basculer une décision.
- **Discrimination indirecte** : même sans ces colonnes, d'autres variables (logement,
  emploi, durée du crédit) les révèlent (AUC de proxy de 0,71 à 0,78).
- **Coût social des erreurs** : un faux positif (65 bons payeurs sur 140 refusés à tort
  dans le jeu de test) prive une personne solvable d'un crédit, avec un effet plus lourd
  pour les groupes déjà moins bien servis ; un faux négatif peut surendetter un emprunteur.
  La matrice de coûts 5/1 ne mesure que la perte de la banque, pas ce préjudice.

## 9. Mises en garde et recommandations

À **ne pas** faire :

- utiliser le score pour décider seul d'un refus, ou communiquer un refus sans motifs
  compréhensibles et sans voie de recours humaine ;
- interpréter les valeurs SHAP comme des causes (elles décrivent le modèle, pas le monde) ;
- tirer des conclusions sur les groupes de moins de 30 demandes (`foreign_worker = no`,
  `male div/sep`, `male mar/wid`) ;
- déployer le modèle sur une population actuelle sans ré-entraînement ni validation.

Avant tout usage réel :

- ré-entraîner sur des données récentes, représentatives et de taille suffisante, avec
  des attributs sensibles correctement codés, et refaire cet audit ;
- retirer les attributs sensibles des features de production et traiter les proxies
  (contrainte d'équité in-processing), avec une décision documentée et validée ;
- mettre en place une revue humaine obligatoire des refus et des cas proches du seuil ;
- surveiller en continu les taux d'acceptation par groupe (Lab 7) avec une alerte sous la
  règle des 4/5 ;
- réaliser l'AIPD (RGPD art. 35) et l'analyse d'impact sur les droits fondamentaux (AI Act
  art. 27).

## 10. Sécurité de la chaîne

- **Image** : l'image du Lab 4 (`localhost:5001/scoring-api:1.0.0`, base
  `python:3.12-slim`) compte **51 CVE HIGH** (0 CRITICAL) côté Debian, plus 6 vulnérabilités
  de sévérité moyenne ou basse dans les paquets Python (`reports/trivy_full.txt`,
  `reports/trivy_critical.txt`) ; une seule HIGH a un correctif publié. L'image durcie
  `scoring-api:distroless` (`packaging/Dockerfile.distroless`, base
  `dhi.io/python:3.12-debian13`, Python 3.12, utilisateur `65532:65532`, sans shell ni
  gestionnaire de paquets) passe de **51 à 19 CVE HIGH/CRITICAL** (18 côté Debian 13, 1
  dans les paquets Python : `setuptools` CVE-2025-47273, corrigée en 78.1.1), 0 CRITICAL
  (`reports/trivy_distroless.txt`). L'API répond à l'identique (`/health`, `/predict`,
  état `healthy`) ; image publiée en `localhost:5001/scoring-api:1.0.0-distroless`
  (digest `sha256:361ba398…`). Base de vulnérabilités Trivy 0.75.0 du 2026-11-23 (cache
  local, `--skip-db-update` : la mise à jour a échoué faute de réseau). L'ONNX de l'image
  est l'export de la v13 (`metadata.json`) ; le champion v14 a les mêmes hyper-paramètres
  et le même seuil.
- **Modèle** : ModelScan détecte le pickle piégé (1 CRITICAL, `posix.system`,
  `reports/modelscan_pickle.txt`) ; l'ONNX servi n'a aucun code à exécuter (fichier ignoré
  par ModelScan, code retour 3) ; le modèle skops du Registry ne demande que `numpy.dtype`.
  Règle CI : échec si ModelScan renvoie 1 ou 2.
- **RBAC** : l'API de prod tourne sous le ServiceAccount `scoring-sa`
  (`k8s/rbac-scoring.yaml`), sans jeton d'API monté, avec un Role limité à `get` sur le
  seul Secret `s3-credentials` ; vérifié par `kubectl auth can-i` (create pods : no,
  list secrets : no, get secret/s3-credentials : yes, dans `storage` : no). Le
  ServiceAccount est déclaré dans l'overlay Git de prod (Argo CD).
- **Secrets** : les identifiants S3 sont synchronisés par External Secrets Operator
  (`k8s/mlflow-creds-source.yaml`) depuis le Secret de référence du namespace `storage` ;
  aucune valeur secrète dans les manifests versionnés.

## 11. Cadre réglementaire

- **AI Act** (règlement (UE) 2024/1689) : en usage pédagogique, aucune obligation (rien
  n'est mis sur le marché). Utilisé pour évaluer la solvabilité de personnes physiques, ce
  système serait **à haut risque** (annexe III, point 5 b). Les obligations de l'annexe III
  ont été reportées au **2 décembre 2027** par le règlement « Digital Omnibus »
  (UE) 2026/1744.
- **RGPD** : article 22 (décision fondée exclusivement sur un traitement automatisé),
  applicable depuis 2018 ; la CJUE a jugé qu'un score de crédit déterminant est une telle
  décision (C-634/21, SCHUFA) et que l'explication doit être compréhensible (C-203/22).
- **Directive (UE) 2023/2225** sur le crédit aux consommateurs, applicable depuis le 20
  novembre 2026 : droit à une intervention humaine en cas d'évaluation automatisée de la
  solvabilité.
- Détail des obligations, des preuves et des écarts : `reports/compliance-ai-act.md`.
