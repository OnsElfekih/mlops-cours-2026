# Model Card — scoring-model v13

## Identification du dataset

- Dataset : `german-credit` (Statlog German Credit).
- Configuration : `dataset.yaml`.
- Variable cible : `credit_risk`.
- Classe positive : `bad`.
- Volume : 1 000 observations et 20 variables explicatives.
- Version DVC : `24b8e38b9c8688d495afc8eb5cb40127`.
- Documentation : [Dataset Card](../docs/dataset-card.md).


Binôme : Ons El Fekih et Eya

Dataset : German Credit

Date : 18 décembre 2026

Statut : prototype pédagogique déployé dans un cluster Kubernetes de laboratoire.

Audit de référence réalisé sur `Ons/m8-governance`. Voir la
[comparaison des deux environnements](../reports/m8/consolidation.md).

## 1. Détails du modèle

- Nom : scoring-model.
- Version : 13.
- Alias MLflow : champion.
- Run MLflow : 41645c9d37064912b1ac81334bce04f1.
- Statut Registry : READY.
- Estimateur : LogisticRegression.
- Prétraitement : pipeline scikit-learn.
- Hyperparamètre C : 0.1.
- Pondération des classes : balanced.
- Random state : 42.
- Classe positive : bad.
- Seuil de décision : 0.3182.
- Objectif : détecter le risque de défaut et réduire le coût des erreurs.
- Coût d'un faux négatif : 5 unités.
- Coût d'un faux positif : 1 unité.

Une probabilité supérieure ou égale au seuil entraîne
une prédiction de refus dans le cadre de la simulation.

### Artefacts

- Modèle MLflow sérialisé au format Skops.
- Export ONNX opset 17.
- Empreinte ONNX SHA256 : 4b7517525ab6398be391bb58404f8584bdb49502cace1ca070d43b99ddaa222e.
- Image de référence : scoring-api:2.1.13.
- Image durcie : localhost:5001/scoring-api:1.0.0-distroless.

### Traçabilité

- Versionnement des données avec DVC.
- Stockage des artefacts et suivi des expériences avec MLflow.
- Orchestration avec Kubeflow Pipelines.
- Versionnement du projet avec Git.
- Commit de référence avant documentation : da0fef7a1dddf8dfc0ef4482ba830310085b9bb4.
- Dépôt : https://github.com/OnsElfekih/mlops-cours-2026
- Licence du dataset : CC BY 4.0 selon dataset.yaml.
- Contact : via le dépôt GitHub du projet.

## 2. Usage prévu

Le modèle sert à expérimenter le scoring de crédit et
le cycle de vie MLOps dans un environnement pédagogique.

Utilisateurs visés : étudiants, enseignants et équipes MLOps.

### Usages interdits

- Refuser automatiquement une demande de crédit réelle.
- Fixer un taux d'intérêt ou un plafond de crédit.
- Utiliser le modèle sur une population différente sans validation.
- Cibler des personnes selon leurs attributs sensibles.
- Réutiliser le modèle pour le logement, l'emploi ou l'assurance.

## 3. Facteurs

Les attributs sensibles étudiés sont :

- age, groupes moins de 25 ans et 25 ans ou plus.
- personal_status.
- foreign_worker.

Le champion utilise ces trois variables parmi ses 20 features.

### Tests de proxy

| Attribut | AUC proxy | Variables révélatrices |
|---|---|---|
| age | 0.772 | housing, personal_status, employment |
| personal_status | 0.707 | age, housing, employment |
| foreign_worker | 0.781 | duration, property_magnitude, purpose |

Ces résultats montrent que retirer un attribut ne garantit
pas la disparition des informations liées à cet attribut.

Les changements de population, d'époque, de conditions
économiques et de distribution des données peuvent modifier
les performances du modèle.

## 4. Métriques

### Performance globale sur le jeu de test du Lab 8

Version : 13

Nombre de demandes : 200

Seuil : 0.3182

| Indicateur | Valeur |
|---|---:|
| ROC AUC | 0.8026 |
| Average Precision | 0.6242 |
| Accuracy | 63.50% |
| Precision | 44.44% |
| Recall | 86.67% |
| F1-score | 0.5876 |
| Taux de refus | 58.50% |
| Taux d'acceptation | 41.50% |
| Coût métier | 105 |

### Comparaison avec les références naïves

| Stratégie | Coût métier |
|---|---:|
| Champion v13 | 105 |
| Tout refuser | 140 |
| Tout accepter | 300 |

Le champion réduit le coût de 25 % par rapport au refus
systématique et de 65 % par rapport à l'acceptation systématique.

Le coût est exprimé en unités de la matrice définie dans
dataset.yaml, et non en monnaie.

### Distinction avec les résultats historiques MLflow

Le run MLflow du champion enregistre une ROC AUC de 0.8094
et un coût métier de 108.

La présente Model Card retient les métriques recalculées
sur le jeu de test du Lab 8 pour assurer la cohérence
avec les analyses Fairlearn et SHAP.

### Performance par groupe

Modele v13
Seuil : 0.3182

#### age

| Groupe | n | Defaut reel | Refus [IC 95 %] | TPR | FPR | Cout/demande |
|---|---|---|---|---|---|---|
| <25 | 39 | 49% | 69% [55% ; 83%] | 89% | 50% | 0.51 |
| >=25 | 161 | 25% | 56% [47% ; 63%] | 85% | 46% | 0.53 |

#### personal_status

| Groupe | n | Defaut reel | Refus [IC 95 %] | TPR | FPR | Cout/demande |
|---|---|---|---|---|---|---|
| female div/dep/mar | 61 | 33% | 70% [57% ; 80%] | 95% | 59% | 0.48 |
| male div/sep | 9 | 33% | 67% [33% ; 100%] | 100% | 50% | 0.33 |
| male mar/wid | 12 | 25% | 58% [25% ; 88%] | 67% | 56% | 0.83 |
| male single | 118 | 29% | 52% [42% ; 60%] | 82% | 39% | 0.53 |

#### foreign_worker

| Groupe | n | Defaut reel | Refus [IC 95 %] | TPR | FPR | Cout/demande |
|---|---|---|---|---|---|---|
| no | 6 | 17% | 33% [0% ; 84%] | 100% | 20% | 0.17 |
| yes | 194 | 30% | 59% [51% ; 66%] | 86% | 47% | 0.54 |

### Indicateurs d'equite

| Attribut | Ecart DP | Ratio acceptation | Ecart EO |
|---|---|---|---|
| age | 0.133 | 0.698 | 0.042 |
| personal_status | 0.188 | 0.611 | 0.333 |
| foreign_worker | 0.259 | 0.611 | 0.274 |


La classe positive représente le risque de défaut et
la sélection Fairlearn correspond donc au refus.

Le TPR mesure la détection des mauvais payeurs.
Le FPR mesure le refus des bons payeurs.

## 5. Données d'évaluation

Le jeu de test contient 200 demandes, soit 20 % du dataset.

La configuration du split utilise random_state=42.

Répartition des classes :

- 60 demandes avec défaut.
- 140 demandes sans défaut.

Certains groupes ont des effectifs inférieurs à 30 :

- male div/sep : 9.
- male mar/wid : 12.
- foreign_worker=no : 6.

Ces effectifs limitent la précision des estimations.

Les intervalles de confiance à 95 % proviennent
des analyses bootstrap de Fairlearn.

Les résultats ne permettent pas de généraliser les
performances à toutes les populations.

## 6. Données d'entraînement

Dataset : Statlog German Credit Data.

Source :
https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data

Citation :
Hofmann, H. (1994). Statlog German Credit Data.
UCI Machine Learning Repository.
https://doi.org/10.24432/C5NC77

Période indiquée dans dataset.yaml : 1973-1975.

Licence indiquée : CC BY 4.0.

Le jeu d'entraînement de référence comporte 800 demandes
et le jeu de test 200 demandes.

Le champion v13 provient du cycle de réentraînement CT.
La taille et la composition exactes du lot utilisé par
ce réentraînement restent à vérifier dans les artefacts MLflow.

Le dataset comprend 7 variables numériques et
13 variables catégorielles.

Les données historiques ne représentent pas nécessairement
les conditions économiques et les populations actuelles.

La variable personal_status combine plusieurs informations
et ne constitue pas une mesure fiable du genre.

## 7. Analyse quantitative

### Disparités observées

Les trois ratios d'acceptation sont inférieurs à 0.80 :

- age : 0.698.
- personal_status : 0.611.
- foreign_worker : 0.611.

Ces écarts constituent des signaux à examiner.
Ils ne suffisent pas à établir une discrimination.

### Stratégies d'atténuation


#### age

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.133 | 0.698 | 0.042 | oui |
| sans_attribut | 111 | +5.7% | 0.154 | 0.599 | 0.094 | non |
| threshold_optimizer_accuracy | 248 | +136.2% | 0.040 | 0.957 | 0.037 | oui |
| threshold_optimizer_cout | 120 | +14.3% | 0.013 | 0.969 | 0.117 | oui |
| exponentiated_gradient | 113 | +7.6% | 0.041 | 0.873 | 0.108 | non |

Test de proxy :
AUC : 0.77167325428195
Variables : {'housing': 0.686034255599473, 'personal_status': 0.6714097496706192, 'employment': 0.6339920948616602}

#### personal_status

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.188 | 0.611 | 0.333 | oui |
| sans_attribut | 119 | +13.3% | 0.172 | 0.492 | 0.389 | non |
| threshold_optimizer_accuracy | 154 | +46.7% | 0.199 | 0.737 | 0.529 | oui |
| threshold_optimizer_cout | 100 | -4.8% | 0.194 | 0.533 | 0.333 | oui |
| exponentiated_gradient | 126 | +20.0% | 0.108 | 0.672 | 0.333 | non |

Test de proxy :
AUC : 0.7066289842850708
Variables : {'age': 0.6414255498634012, 'housing': 0.6102308795487577, 'employment': 0.6056009631538126}

#### foreign_worker

| Strategie | Cout | Variation cout | Ecart DP | Ratio acceptation | Ecart EO | Attribut utilise |
|---|---|---|---|---|---|---|
| champion | 105 | +0.0% | 0.259 | 0.611 | 0.274 | oui |
| sans_attribut | 107 | +1.9% | 0.129 | 0.742 | 0.119 | non |
| threshold_optimizer_accuracy | 178 | +69.5% | 0.034 | 0.959 | 0.559 | oui |
| threshold_optimizer_cout | 103 | -1.9% | 0.077 | 0.845 | 0.136 | oui |
| exponentiated_gradient | 108 | +2.9% | 0.165 | 0.670 | 0.163 | non |

Test de proxy :
AUC : 0.7809736015618368
Variables : {'duration': 0.7650093370681607, 'property_magnitude': 0.6739920210508445, 'purpose': 0.6736779560308973}


### Interprétation

Pour age, ExponentiatedGradient améliore le ratio
d'acceptation de 0.698 à 0.873.

Le coût passe de 105 à 113, soit une augmentation de 7.6 %.
L'écart Equalized Odds augmente de 0.042 à 0.108.

Pour personal_status, aucune stratégie testée n'atteint
un ratio d'acceptation de 0.80.

Pour foreign_worker, ThresholdOptimizer avec objectif coût
obtient un ratio de 0.845 et un coût de 103.

Cette approche utilise cependant l'attribut sensible
lors de la prédiction.

Le groupe foreign_worker=no ne contient que six observations,
ce qui limite la fiabilité de la comparaison.

### Décision retenue

Aucune mitigation n'est déployée à ce stade.

Le champion v13 reste la référence du laboratoire.
ExponentiatedGradient constitue une piste à approfondir
pour age, sans garantie d'amélioration sur tous les critères.

Une validation sur davantage de données et sur un jeu
indépendant reste nécessaire avant toute promotion.

### Explicabilité SHAP

Estimateur : LogisticRegression.

Méthode : LinearExplainer.

Espace des contributions : log-odds.

| Rang | Variable | Importance SHAP |
|---|---|---|
| 1 | checking_status | 0.5340 |
| 2 | savings_status | 0.2776 |
| 3 | installment_commitment | 0.2529 |
| 4 | credit_history | 0.2474 |
| 5 | purpose | 0.2300 |
| 6 | personal_status | 0.2290 |
| 7 | other_payment_plans | 0.1960 |
| 8 | duration | 0.1709 |
| 9 | credit_amount | 0.1424 |
| 10 | own_telephone | 0.1393 |
| 11 | employment | 0.1368 |
| 12 | property_magnitude | 0.1332 |
| 13 | housing | 0.1096 |
| 14 | existing_credits | 0.0562 |
| 15 | num_dependents | 0.0492 |
| 16 | foreign_worker | 0.0419 |
| 17 | age | 0.0366 |
| 18 | other_parties | 0.0227 |
| 19 | residence_since | 0.0167 |
| 20 | job | 0.0066 |

![Importance globale](../reports/shap_summary_bar.png)

![Distribution SHAP](../reports/shap_beeswarm.png)

Les attributs sensibles occupent les rangs suivants :

- personal_status : 6.
- foreign_worker : 16.
- age : 17.

### Explications individuelles

| Demande | Probabilité de défaut | Décision simulée |
|---|---:|---|
| 230 | 0.884 | Refus |
| 160 | 0.032 | Accord |
| 807 | 0.318, valeur arrondie | Accord |

![Refus net](../reports/shap_waterfall_refus_net.png)

![Acceptation nette](../reports/shap_waterfall_acceptation_nette.png)

![Cas limite](../reports/shap_waterfall_cas_limite.png)

Pour la demande 807, le statut `foreign_worker = no` contribue à l'accord
(−0,52 en log-odds). En modifiant un seul attribut à la fois, le passage
à `foreign_worker = yes`, au groupe d'âge inférieur à 25 ans ou à certains
statuts personnels suffit à inverser la décision. La proximité du seuil
justifie une revue humaine de ce type de dossier.

Les tests contrefactuels décrivent le comportement du
modèle et ne démontrent pas une relation causale.

Rapport détaillé :
[Explications individuelles](../reports/explanations_local.md).

## 8. Considérations éthiques

Le modèle peut reproduire des biais présents dans
les données historiques. Le jeu reflète les crédits accordés à l’époque.
Il ne permet pas d’observer le remboursement des dossiers refusés.

L'utilisation directe d'attributs sensibles et la présence
de variables proxy nécessitent une analyse approfondie.

Un faux positif peut exclure un demandeur solvable.
Un faux négatif peut entraîner un risque financier.

La seule optimisation du coût métier ne suffit pas
à garantir l'équité du modèle.

Les décisions réelles exigeraient une supervision humaine,
une possibilité de contestation et une validation adaptée
à la population concernée.

## 9. Mises en garde et recommandations

- Ne pas utiliser ce prototype pour des décisions réelles.
- Collecter des données récentes et représentatives.
- Augmenter les effectifs des groupes sous-représentés.
- Évaluer les disparités sur un jeu indépendant.
- Vérifier la calibration des probabilités.
- Contrôler les variables proxy et les effets indirects.
- Surveiller la dérive des données et des performances.
- Réaliser les audits avant chaque promotion de modèle.
- Documenter les limites et les décisions de gouvernance.

## 10. Sécurité de la chaîne

### Durcissement de l'image

| Indicateur | Image Lab 4 | Image durcie |
|---|---:|---:|
| Vulnérabilités HIGH | 61 | 17 |
| Vulnérabilités CRITICAL | 0 | 0 |
| Vulnérabilités HIGH corrigibles | 12 | 0 |

La réduction des vulnérabilités HIGH atteint 72.13 %.

L'image durcie utilise une base DHI Distroless et
un utilisateur non-root 65532.

Le runtime ne contient pas de shell.
Pip a été retiré du venv après installation des dépendances.

La vulnérabilité CVE-2025-47273 n'est plus détectée
dans le scan final.

Les endpoints health, version, predict et metrics
ont été testés avec succès.

La comparaison sur une demande de référence confirme
une probabilité identique avant et après durcissement.

Cette vérification ne constitue pas un test exhaustif
d'équivalence sur toutes les entrées.

### Sécurité des artefacts

ModelScan détecte une anomalie CRITICAL dans le pickle
de démonstration malicious.pkl.

Le fichier ONNX est ignoré par le scanner pour cause
de format non pris en charge. Cette absence de détection
ne certifie pas sa sécurité.

L'audit Skops du champion identifie numpy.dtype
comme type non approuvé par défaut.

### Rapports

- [Trivy initial](../reports/trivy_critical.txt)
- [Trivy Distroless](../reports/trivy_distroless.txt)
- [Trivy vulnérabilités corrigibles](../reports/trivy_distroless_fixable.txt)
- [ModelScan Pickle](../reports/modelscan_pickle.txt)
- [ModelScan ONNX](../reports/modelscan_onnx.txt)
- [Audit Skops](../reports/skops_audit.txt)

### RBAC et gestion des secrets

Les ressources RBAC sont appliquées et les tests
de permissions ont réussi.

Le ServiceAccount scoring-sa limite la lecture au Secret
s3-credentials dans le namespace scoring.

Le montage automatique du token est désactivé.

Le rendu Kustomize et les cinq tests Kubernetes sont validés.
Le déploiement effectif de cette identité est validé le 18 décembre 2026.

- Argo CD : scoring-prod, Synced et Healthy.
- Branche de déploiement : Ons/m8-governance.
- Révision : ac83395edf7bc31e84cc187d9a8d6344082a0af1.
- InferenceService scoring-model : ServiceAccount scoring-sa.
- Pod de scoring : Running.
- Nombre de volumes de jeton Kubernetes : 0.
- Validation automatique du Lab 8 : 29/29.

Preuves :

- [Déploiement RBAC](../reports/m8/screenshots/rbac-production-validation.png)
- [Absence de jeton Kubernetes](../reports/m8/screenshots/rbac-token-validation.png)
- [Validation du Lab 8](../reports/m8/check-m8-final.txt)

L'image distroless a été validée séparément.
Le déploiement KServe conserve l'image scoring-api:2.1.13.
La branche main reste inchangée.

External Secrets Operator v2.11.0 est installé et opérationnel.

Le SecretStore course-secrets est Valid et Ready.
L'ExternalSecret s3-credentials est SecretSynced.

L'intervalle de synchronisation est de 1 minute.

Le test de recréation du Secret a réussi.
Les deux identifiants restaurés correspondent à la source.

Les services KServe sont restés Ready lors des vérifications.

- [Manifeste RBAC](../k8s/rbac-scoring.yaml)
- [Manifeste External Secrets](../k8s/mlflow-creds-source.yaml)


## 11. Cadre réglementaire

Le projet reste un prototype pédagogique.

Dans le champ d'application européen, le scoring de crédit
réel des personnes physiques relève de l'annexe III,
point 5(b), de l'AI Act.

Les obligations concernées pour les systèmes à haut risque
de l'annexe III s'appliquent à partir du 2 décembre 2027,
selon le règlement (UE) 2026/1744.

Les obligations relatives à la protection des données
et aux décisions automatisées doivent être examinées
indépendamment de ce calendrier.

Les contrôles réalisés ne constituent pas une certification
de conformité réglementaire.

Voir le rapport :
[Rapport de conformité AI Act et RGPD](../reports/compliance-ai-act.md).
