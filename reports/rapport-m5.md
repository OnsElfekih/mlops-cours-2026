# Rapport — Lab 5 : serving avec KServe

Binôme : Ons Elfekih et Eya
Dataset : `german-credit`
Modèle : `scoring-model` v2.0.0
Seuil de décision servi : 0.3182
Classe positive : `bad`

## 1. Résumé

Le Lab 5 met en place une API de prédiction du risque de crédit
German Credit avec KServe, Knative Serving et une passerelle Kourier
sur un cluster Kubernetes kind.

Le service principal `scoring-model` utilise FastAPI et ONNX Runtime.
Son image de production est
`localhost:5001/scoring-api:2.0.0`.

Le déploiement prend en charge l'autoscaling, le scale-to-zero,
le déploiement canary et la promotion d'une nouvelle version.
À la fin du lab, la version 2.0.0 reçoit 100 % du trafic.

Une comparaison complémentaire a été réalisée avec BentoML.
Le déploiement Triton a été tenté, mais son image n'a pas pu être
téléchargée en raison d'un délai d'attente réseau.

## 2. Benchmark de latence

Les tests ont été exécutés avec Locust sur l'endpoint `/predict`.

| Run | Requêtes | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Erreurs (%) |
|---|---:|---:|---:|---:|---:|---:|
| run_100 | 56557 | 474.8 | 4 | 7 | 16 | 0.00 |
| run_500 | 212548 | 1187.1 | 160 | 230 | 370 | 0.00 |
| run_1000 | 262791 | 1457.2 | 460 | 670 | 940 | 0.01 |

Le débit augmente avec le nombre d'utilisateurs, jusqu'à
environ 1457 requêtes par seconde dans les tests réalisés.

La dégradation des latences apparaît dès le passage de
100 à 500 utilisateurs. Le P99 passe de 16 ms à 370 ms,
puis atteint 940 ms pour 1000 utilisateurs.

Le test à 1000 utilisateurs a enregistré 18 erreurs HTTP 502,
soit environ 0.007 % des requêtes.

Ces résultats montrent une augmentation du débit accompagnée
d'une hausse importante du temps de réponse sous forte charge.

### Benchmarks réalisés par Eya

| Run | Requêtes | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Erreurs (%) |
|---|---:|---:|---:|---:|---:|---:|
| 100 | 54304 | 455.4 | 5 | 13 | 25 | 0.00 |
| 500 | 417839 | 2320.8 | 5 | 10 | 30 | 0.00 |
| 1000 | 595605 | 3307.3 | 88 | 160 | 210 | 0.00 |

Eya a utilisé quatre processus Locust pour les tests
à 500 et 1000 utilisateurs.

Les deux séries ne constituent pas une comparaison
contrôlée : les configurations de génération de charge
et les conditions d'exécution peuvent différer.

Les résultats sont conservés séparément dans
`reports/m5/` et `reports/m5-eya/`.

## 3. Scale-up observé

| Run | Pods (max observé) | CPU moyen par pod | Temps pour atteindre ce nombre de pods |
|---|---|---|---|
| run_100 | Non confirmé | Non mesuré | Non mesuré |
| run_500 | Non confirmé | Non mesuré | Non mesuré |
| run_1000 | 5 | Non mesuré | Non mesuré |

Le journal d'autoscaling confirme que Knative a atteint
5 réplicas actifs pendant le test à 1000 utilisateurs.

Une phase observée commence à 12:48:35 avec 3 réplicas
actifs pour 5 souhaités. À 12:50:59, les 5 réplicas
sont actifs, soit 144 secondes entre ces observations.
Il ne s'agit pas du temps complet de scale-up.

Après la diminution du trafic, les réplicas passent
à 2 à 12:52:28, puis à 1 à 12:52:57 et à 0 à 12:53:28.

Le scale-to-zero est donc confirmé.
Délai exact depuis la dernière requête : non mesuré.
Démarrage à froid observé : 3.655 secondes.

Les observations proviennent du journal local
`reports/m5/autoscaling_run_1000.log`,
qui n'est pas inclus dans le dépôt Git.

### Observations complémentaires d'Eya

| Run | Pods maximum | CPU moyen par pod |
|---|---:|---:|
| 100 | 4 | environ 130m |
| 500 | 5 | environ 210m |
| 1000 | 5 | environ 900m |

Ces valeurs proviennent des observations rapportées
par Eya. Les cinq réplicas ont atteint leur plafond
configuré au test de 1000 utilisateurs.

Eya a mesuré un démarrage à froid de 3,96 secondes
et estimé le scale-to-zero à environ deux minutes.

## 4. Analyse canary

Une répartition de trafic 90/10 a été configurée entre
les versions 1.0.0 et 2.0.0.

Sur 200 requêtes :

- Version 1.0.0 : 185 requêtes, soit 92.5 %.
- Version 2.0.0 : 15 requêtes, soit 7.5 %.

La répartition théorique était de 180 requêtes vers la
version 1.0.0 et 20 vers la version 2.0.0.

L'écart observé est de 5 requêtes par version,
soit 2.5 points de pourcentage.

Cette variation est compatible avec une répartition
probabiliste du trafic.

Après validation du routage, la version 2.0.0 a été promue
à 100 % du trafic.

La révision de production finale est
`scoring-model-predictor-00003`.

### Validation canary réalisée par Eya

Pour 200 requêtes, Eya a observé :

- Version 1.0.0 : 177 requêtes, soit 88,5 %.
- Version 2.0.0 : 23 requêtes, soit 11,5 %.

Cette distribution est cohérente avec la configuration
90/10. Eya a également validé la promotion de la version
2.0.0 à 100 % du trafic.

## 5. Points d'amélioration

1. Ajuster la cible de concurrence Knative afin de limiter
   l'augmentation des latences sous forte charge.

2. Comparer plusieurs valeurs de `maxReplicas` pour déterminer
   le compromis entre débit, ressources consommées et latence.

3. Mesurer la consommation CPU et mémoire de chaque pod pendant
   les prochains benchmarks.

4. Mesurer le temps de scale-up et le délai de scale-to-zero
   à partir d'horodatages Kubernetes.

5. Étudier le traitement par lots pour améliorer le débit
   des prédictions.

6. Répéter les benchmarks pour évaluer la variabilité des mesures.

## 6. (Optionnel) Comparatif des serveurs et bonus batch

Deux serveurs ont été comparés avec les mêmes paramètres Locust :
20 utilisateurs simultanés, une durée de 60 secondes et
l'endpoint `/predict`.

| Serveur | Protocole | P50 (ms) | P95 (ms) | P99 (ms) | Image | Mémoire du pod |
|---|---|---:|---:|---:|---|---|
| FastAPI + ONNX Runtime (`scoring-model`) | V1 `/predict` | 3 | 5 | 9 | `localhost:5001/scoring-api:2.0.0` | Non mesurée |
| BentoML + scikit-learn (`scoring-bento`) | V1 `/predict` | 16 | 44 | 88 | `localhost:5001/scoring-bento:1.0.0` | Non mesurée |
| Triton + ONNX Runtime (`scoring-triton`) | V2 | Non mesuré | Non mesuré | Non mesuré | `nvcr.io/nvidia/tritonserver:23.05-py3` | Non mesurée |

### Résultats de débit

| Serveur | Requêtes | Débit (req/s) | Erreurs (%) |
|---|---:|---:|---:|
| FastAPI | 5 868 | 98.54 | 0.00 |
| BentoML | 5 415 | 90.91 | 0.00 |

FastAPI présente un débit supérieur d'environ 8.4 % dans
les conditions testées.

Sa latence P95 est de 5 ms, contre 44 ms pour BentoML.
Les deux serveurs terminent les tests sans erreur.

Ces mesures décrivent uniquement les conditions du benchmark.
Elles ne démontrent pas une supériorité générale d'un framework.

### Tentative de déploiement Triton

Le modèle ONNX a été préparé et transféré vers le stockage
S3 compatible utilisé par KServe.

Le conteneur d'initialisation du stockage a terminé son exécution,
mais le téléchargement de l'image NVIDIA Triton a échoué.

Erreur observée :

`Failed to pull image: read: connection timed out`

La révision Knative a ensuite signalé
`ProgressDeadlineExceeded`.

L'InferenceService Triton a été supprimé après diagnostic.
Aucune mesure de performance Triton n'a donc été obtenue.

### Bonus batch

Le benchmark batch de 50 n'a pas été exécuté par Ons.
Eya a réalisé ce test avec Locust.

| Run | Requêtes | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Erreurs (%) |
|---|---:|---:|---:|---:|---:|---:|
| batch_50 | 5583 | 94.5 | 10 | 21 | 28 | 0.00 |

Pour 50 observations par requête, le débit correspond
à environ 4 725 prédictions par seconde.

Ces résultats figurent dans
`reports/m5-eya/batch_50_stats.csv`.

Une comparaison batch/unitaire dans des conditions
identiques reste à réaliser.


## 7. Synthèse du binôme

### Contributions retenues

- Ons : API FastAPI et ONNX Runtime, manifests KServe,
  autoscaling, canary, tests Locust, comparaison BentoML
  et préparation Triton.
- Eya : mesures CPU et mémoire, benchmarks avec quatre
  processus Locust, test batch de 50 observations.
- Version commune : script de monitoring combinant
  KServe, Knative, état des pods et ressources.

### Traçabilité

- `reports/rapport-m5-ons.md` : rapport original d'Ons.
- `reports/rapport-m5-eya.md` : rapport original d'Eya.
- `reports/m5/` : benchmarks d'Ons.
- `reports/m5-eya/` : benchmarks d'Eya.

### Validation de l'intégration

La version intégrée a passé `make check-m5`
avec 14/14 vérifications réussies le 30 novembre 2026.

La fusion vers `Ons/mlops-improvements`
reste soumise à la relecture du binôme.
