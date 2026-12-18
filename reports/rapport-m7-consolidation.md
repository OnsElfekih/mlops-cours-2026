# Rapport de consolidation — Lab 7

Date : 18 décembre 2026

Binôme : Ons El Fekih et Eya

Branche : Ons/mlops-improvements

## 1. Objectif

Consolider les deux réalisations du Lab 7 afin de produire
une solution commune de monitoring et d'observabilité ML.

La branche main reste inchangée pendant la consolidation.

## 2. Sources de travail

| Auteur | Branche | Pull Request |
|---|---|---|
| Ons | Ons/m7-monitoring | #29 |
| Eya | eya/m7-monitoring | #26 |
| Eya | eya/m7-observabilite | #30 |

Révisions comparées :

- Ons : da0fef7
- Eya, instrumentation : a4c3231
- Eya, observabilité : 0ebc847

## 3. Comparaison technique

Les deux réalisations utilisent une instrumentation identique
pour les métriques Prometheus et la journalisation des prédictions.

Les scripts de trafic, d'analyse canary, de détection du drift,
les règles d'alerte, le CronJob Evidently, le dashboard Grafana
et les tests de monitoring sont identiques.

Les différences portent essentiellement sur la documentation,
les ressources Grafana, la vérification du dashboard et les images
de serving référencées par GitOps.

## 4. Choix de consolidation

| Composant | Version retenue | Justification |
|---|---|---|
| Instrumentation API | Commune | Code identique |
| Dashboard Grafana | Commune | Définition JSON identique |
| Détection du drift | Commune | Algorithme identique |
| Alertes Prometheus | Commune | Règles identiques |
| Alertmanager | Commune | Configuration identique |
| Dockerfile Evidently | Eya | Documentation des étapes de build |
| Dockerignore Evidently | Eya | Documentation de la liste blanche |
| Dépendances Evidently | Eya | Versions identiques et documentées |
| PodMonitor | Eya | Documentation du scraping des pods Knative |
| Kustomization Grafana | Eya | Documentation du chargement du dashboard |
| Ressources Grafana | Ons | Demande 256Mi et limite 1Gi |
| Script check.sh | Ons | Variante validée sur le cluster Ons |
| Overlays GitOps | Ons | Image GHCR 2.1.13 testée sur le cluster Ons |
| Rapports et captures | Ons et Eya | Conservation des deux expérimentations |

Les cinq fichiers repris de la branche Eya ne modifient
pas le comportement de la solution.

## 5. Résultats des expérimentations

| Indicateur | Ons | Eya |
|---|---:|---:|
| Validation personnelle du Lab 7 | 15/15 | 15/15 |
| Champion conservé | v13 | v14 |
| ROC AUC du champion | 0.8026 | 0.8094 |
| Captures | 7 | 10 |
| Fichiers d'analyse canary | 8 | 8 |

Les résultats proviennent de deux environnements MLflow distincts.
Les numéros de versions des modèles ne sont pas directement comparables.

Aucune supériorité de modèle ne peut être déduite de ces seuls résultats.

## 6. Configuration GitOps retenue

La consolidation propose la même image de serving pour
les environnements staging et production :

ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.13

Cette image a été utilisée pendant les expérimentations Ons.

Le registry local de Eya n'est pas retenu dans la configuration commune.

La production de main référence auparavant le tag 2.1.57.
Le changement vers 2.1.13 doit donc être validé explicitement
avant la fusion et le déploiement de la configuration commune.

## 7. Livrables

- [Rapport Ons](rapport-m7.md)
- [Rapport Eya](rapport-m7-eya.md)
- [Captures Ons](m7/screenshots/)
- [Captures Eya](m7/eya/screenshots/)
- [Analyse canary Ons](m7/canary-analysis.md)
- [Analyse canary Eya](m7/eya/canary-analysis.md)

Les rapports historiques sont conservés séparément.

## 8. Validation commune

Les validations personnelles ont obtenu 15/15.

Les contrôles de la solution consolidée ont obtenu
les résultats suivants le 18 décembre 2026.

| Contrôle | Résultat |
|---|---|
| Tests du monitoring | 13/13 |
| Tests unitaires du projet | 50/50 |
| Liens documentaires | 39/39 |
| Trafic normal | 1199 demandes |
| Requêtes en erreur | 0 |
| Taux de refus | 58 % |
| Score moyen | 0.409 |
| Job Evidently | Complete |
| Données de référence | 800 lignes |
| Données courantes Loki | 1199 demandes |
| Variables en dérive | 0/20 |
| Seuil PSI | 0.25 |
| PSI maximal | 0.117 (credit_amount) |
| Validation make check-m7 | 15/15 |

Preuves :

- [Validation automatique](m7/consolidation/check-m7-final.txt)
- [Logs Evidently](m7/consolidation/evidently-job.log)
- [Capture de validation](m7/consolidation/check-m7-consolidation.png)

Ces contrôles ont été réalisés sur le cluster existant.
La production reste pilotée par la branche Ons/m8-governance.

La synchronisation Argo CD de la branche consolidée
est validée sur l'environnement staging.

- Branche : Ons/mlops-improvements.
- Révision technique validée : e205cc5.
- Synchronisation Argo CD : Synced.
- KServe et Knative : Ready.
- Trafic staging : 234 demandes, 0 erreur.
- Pod staging : Running, 2/2.
- Redémarrages du pod : 0.
- Production Lab 8 : Synced et Healthy, RBAC conservé.

### Particularité du scale-to-zero

Le staging conserve minReplicas=0 et maxReplicas=1.

KServe indique Ready=True, mais modelStatus.transitionStatus
reste InProgress. Argo CD affiche donc Progressing.

L'absence d'erreurs lors des tests et l'égalité entre
la dernière révision créée et la dernière révision prête
confirment le fonctionnement du service lors de la validation.

Ce comportement est documenté dans :
https://github.com/kserve/kserve/issues/6079

La configuration scale-to-zero est conservée afin de limiter
la consommation des ressources du cluster.

La fusion dans main sera réalisée après validation et relecture
du travail commun par le binôme.

## 9. Perspectives

- Automatisation des promotions canary et du rollback.
- Suivi de la performance avec des labels retardés.
- Optimisation orchestrée des hyperparamètres.
- Audit de gouvernance, sécurité, équité et explicabilité au Lab 8.
