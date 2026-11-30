# Rapport — Lab 6 : CI/CD/CT de bout en bout

Projet : mlops-cours-2026
Dépôt : OnsElfekih/mlops-cours-2026
Branche de travail : Ons/m6-gitops
Dataset : german-credit
Date : 30 novembre 2026

État actuel :
- Champion MLflow : version 13
- Modèle servi en staging : version 12
- Modèle servi en production : version 12
- Image KServe actuelle : scoring-api:2.0.0

## 1. Architecture

Le Lab 6 met en place trois mécanismes complémentaires :
l'intégration continue (CI), le déploiement continu (CD)
et le réentraînement continu (CT).

Chaîne CI/CD prévue :

GitHub
  → GitHub Actions (tests, build)
  → GHCR (images Docker)
  → Git (manifests Kustomize)
  → Argo CD (synchronisation)
  → KServe (staging et production)

Chaîne CT validée :

Données German Credit
  → Evidently (détection de dérive)
  → MLflow (stockage du lot et du rapport)
  → Webhook FastAPI (contrôle du jeton)
  → Kubeflow Pipelines (réentraînement)
  → MLflow Model Registry (challenger)
  → Promotion gate (validation)
  → MLflow Model Registry (champion)

GitHub Actions doit construire et publier les images.
Argo CD lit Git et applique les manifests Kubernetes.
KServe sert les prédictions à partir des images déployées.

Le webhook reçoit l'événement Evidently et soumet
le pipeline KFP. Le pipeline entraîne un candidat
et vérifie les critères de promotion.

Le pipeline CT a été exécuté avec succès.
L'intégration CI/CD complète reste à finaliser.

## 2. Temps du cycle

Date de l'expérience : 30 novembre 2026.

| Étape | Observation | Résultat |
|---|---|---|
| Détection Evidently | 19:50:34 | Dérive de 15 % |
| Déclenchement KFP | Run ct-evidently-drift-20261130-195455 | Accepté |
| Exécution CT | 19:55:15 à 20:00:17, jusqu'à la fin de la gate | Environ 5 min 02 s |
| Publication de l'image GHCR | Reportée | Non mesurée |
| Déploiement staging de v13 | Reporté | Non mesuré |
| Canary 10 % puis promotion | Reporté | Non mesuré |
| Cycle CI/CD/CT complet | Non exécuté de bout en bout | Non mesuré |

Les horaires du pipeline sont issus des événements
Kubernetes. Le temps du cycle complet ne peut pas
encore être calculé, car les étapes de publication
et de déploiement restent à réaliser.

L'exécution CT comporte sept composants KFP :
ingest-ct-data, validate-data, prepare-features,
train-model, evaluate-model, register-challenger
et promotion-gate.

## 3. Gates et décisions

### Détection de dérive

Evidently a comparé les données de référence
à un lot simulé de 1 000 demandes étiquetées.

Résultats :
- 20 variables explicatives
- 3 variables en dérive
- Part de dérive : 15 %
- Variables : duration, credit_amount, age
- Facteur de simulation : 1.5
- Seuil de déclenchement CT : 10 %

Le rapport a été enregistré dans l'expérience
MLflow scoring-drift.

### Validation du réentraînement

Le webhook a déclenché le run KFP :

9c764e4e-0fa8-42f4-a9ec-1a4deb9ddf51

Statut final : SUCCEEDED.

La gate compare les performances du challenger
et de l'ancien champion sur les mêmes données.

| Indicateur | Champion v12 | Challenger v13 |
|---|---:|---:|
| ROC-AUC | 0.8050 | 0.8094 |
| Coût métier | 124 | 108 |

Règles :
- ROC-AUC >= 0.70 : validée
- Coût métier <= 124 : validée

Décision : PROMOTED.

La version 13 a remplacé la version 12 comme
champion dans MLflow.

Le coût métier a diminué de 12,9 %.

### Validation ONNX

La version 13 a été exportée en ONNX dans
un dossier temporaire.

- Taille : 11 326 octets
- Seuil de décision : 0.3182
- Vérification SHA256 : réussie
- Vérification de la structure ONNX : réussie
- Comparaison MLflow / ONNX : 5 observations
- Écart maximal : 0.00000005

L'export ONNX est validé.

### Canary

Le canary KServe de la version 13 reste à tester.
Les environnements staging et production servent
encore la version 12.

Aucune décision de promotion du trafic ou de
rollback n'a été prise.

## 4. Points d'attention

Le webhook utilise CT_WEBHOOK_TOKEN pour contrôler
les demandes de réentraînement.

Un appel sans jeton retourne HTTP 401.
Le serveur écoute sur 127.0.0.1:8095.

Le mécanisme CT applique un seuil de dérive et
des protections contre les déclenchements répétés.

La gate empêche la promotion d'un candidat qui
ne respecte pas les critères de performance
et de coût métier.

La mise en production automatique a été désactivée
pendant les tests avec CT_AUTO_RELEASE=0.

Le nouveau champion existe dans MLflow, mais
cela ne modifie pas automatiquement le modèle
déployé dans KServe.

Le déploiement doit passer par Git, la CI,
la validation staging et la stratégie canary.

Le retour arrière devra être validé lors des
étapes GitOps restantes.

Le jeton du webhook est conservé dans .env,
qui est ignoré par Git.

## 5. Différences avec la prod

Le Lab 6 fonctionne dans un cluster Kubernetes
local créé avec kind.

L'environnement utilise des images Docker locales,
des port-forwards et des données de dérive simulées.

Une mise en production réelle nécessiterait :
- Des secrets gérés dans Kubernetes
- Une authentification des services
- Des environnements séparés
- Un accès Git avec des permissions limitées
- Une validation humaine avant déploiement
- Des données récentes avec étiquettes vérifiées
- Une surveillance des performances du modèle
- Des métriques métier et des alertes
- Une procédure de rollback testée
- Un journal d'audit des décisions

Le canary devra être validé avant toute promotion
du trafic vers une nouvelle version.

L'intégration CI/CD définitive sera réalisée après
comparaison et consolidation des branches du binôme.

## 6. Captures d'écran

Éléments à joindre au rapport :

1. MLflow : expérience scoring-drift et rapport Evidently.
2. Kubeflow : exécution CT avec statut SUCCEEDED.
3. Kubeflow : rapport de promotion de la version 13.
4. MLflow Registry : champion v13 et previous_champion v12.
5. Argo CD : application staging Synced et Healthy.
6. KServe : modèle v12 servi en staging et production.

Captures à ajouter après intégration :
- GitHub Actions : workflow CI réussi.
- GHCR : image du modèle réentraîné publiée.
- Argo CD : synchronisation du modèle v13.
- KServe : canary 10 % et promotion ou rollback.

Les étapes de commit, push, merge et déploiement
sont reportées jusqu'à l'intégration des travaux
du binôme.
