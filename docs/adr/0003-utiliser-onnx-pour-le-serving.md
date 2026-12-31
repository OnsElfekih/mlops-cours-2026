# ADR-0003 — Utiliser ONNX pour le serving du modèle

- **Statut :** accepté
- **Date :** 2026-12-31
- **Auteur(s) :** @OnsElfekih
- **Relu par :** @Eya0519
- **Périmètre :** socle (Lab 4)
- **Liens :** PR #15, PR #16, PR #20,
  [benchmark ONNX](../../reports/benchmark.md)

## Contexte

Cet ADR documente rétrospectivement une décision technique prise pendant le Lab 4. Il est rédigé le 31 décembre 2026 à partir des résultats et des artefacts conservés.

Le modèle de scoring doit être déployé dans une API
conteneurisée et exécuté sur Kubernetes.

Le serving doit limiter la latence d'inférence,
la consommation des ressources et les dépendances
à l'environnement d'entraînement.

La solution doit également préserver les performances
du modèle et permettre la traçabilité de son artefact.

## Options envisagées

| Option | Avantages | Inconvénients |
|---|---|---|
| Pipeline scikit-learn | Intégration Python directe | Latence mesurée plus élevée |
| Export ONNX | Inférence rapide, portabilité, séparation entraînement-serving | Conversion et tests de compatibilité nécessaires |
| Conserver le modèle sans optimisation | Aucun travail de conversion | Aucun gain de performance |

## Décision

Nous retenons ONNX comme format d'export du modèle
destiné au serving.

Le benchmark du modèle v12 compare 1000 appels par
backend après 10 appels de chauffe.

La latence médiane passe de 3.451 ms avec scikit-learn
à 0.077 ms avec ONNX Python, soit une accélération
d'un facteur 44.7.

Le champion v13 est exporté avec les opsets ai.onnx 17 et ai.onnx.ml 2.
Son empreinte SHA-256 est conservée dans metadata.json
pour identifier l'artefact déployé.

## Conséquences

- **Positives :** réduction de la latence d'inférence,
  portabilité du modèle et traçabilité de l'artefact.
- **Négatives / dette acceptée :** chaque nouveau modèle
  doit être compatible avec ONNX et faire l'objet de
  tests après conversion. Le benchmark v12 ne garantit
  pas les mêmes performances pour les versions futures.
- **Vérification :** contrôles du Lab 4, tests de l'API,
  analyse ModelScan, vérification de l'empreinte ONNX
  et comparaison des prédictions après export.
  Le benchmark devra être rejoué si le modèle ou le
  moteur d'inférence change.

## Acceptation commune

Décision acceptée le 31 décembre 2026. Revue GitHub : PR #42.
