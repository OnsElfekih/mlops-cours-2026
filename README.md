# Cours MLOps — repo du cours (2026)

Repo de travail du cours **Machine Learning Operations** (36 h, cycle ingénieur informatique).
Vous le copiez au Lab 0 et vous y travaillez **jusqu'à la soutenance** : chaque lab y ajoute
une brique, et le résultat final est votre mini-projet.

> [!NOTE]
> **En binôme**, deux organisations au choix : un repo commun (un membre le crée à partir de
> celui-ci, bouton **Use this template** ou fork, l'autre le clone) ou deux repos coordonnés
> (chacun crée le sien). Ajoutez votre partenaire et l'enseignant comme collaborateurs.
> Détails : Lab 0, étape 3.

## Projet en ligne

| | |
|---|---|
| URL | <https://scoring-api-505615962031.europe-west1.run.app> |
| Essayer une prédiction | [`/docs`](https://scoring-api-505615962031.europe-west1.run.app/docs), puis `POST /predict` |
| Fournisseur et service | Google Cloud, Cloud Run, région `europe-west1` (Belgique) |
| Image | `ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.27`, publiée par la CI |
| Modèle | `scoring-model@champion`, version 13 (affichée sur `/metadata`) |

**Déployer** (Cloud Shell ou poste avec `gcloud`, projet lié à un compte de facturation) :

```bash
gcloud services enable run.googleapis.com
gcloud run deploy scoring-api \
  --image ghcr.io/onselfekih/mlops-cours-2026/scoring-api:2.1.27 \
  --region europe-west1 --port 8000 --allow-unauthenticated \
  --cpu 1 --memory 512Mi --min-instances 0 --max-instances 2 \
  --set-env-vars LOG_PREDICTIONS=false
```

Depuis la console, réglez aussi la **sonde de démarrage** sur le port 8000 : elle garde sinon
le port 8080 par défaut et la révision ne devient jamais prête.

**Vérifier** :

```bash
URL=https://scoring-api-505615962031.europe-west1.run.app
curl -fsS "$URL/health"
curl -fsS "$URL/metadata" | jq .model
uv run python packaging/sample_request.py > /tmp/request.json
curl -fsS -X POST "$URL/predict" -H "Content-Type: application/json" -d @/tmp/request.json
```

**Mettre à jour le modèle** : exporter le nouveau champion en ONNX (Lab 4) et le fusionner dans
`main`. La CI publie une nouvelle image ; relancez `gcloud run deploy` avec son tag.

**Coûts** : facturation à la requête, 2 instances au plus, zéro instance sans trafic (la première
requête attend le démarrage), alerte de budget à 10 $ par mois. Supprimer le service après
l'évaluation : `gcloud run services delete scoring-api --region europe-west1`.

## Démarrage

```bash
git clone git@github.com:VOTRE_USER/mlops-cours-2026.git && cd mlops-cours-2026
make prefetch    # avant la séance : images du socle (~3 Go)
make up          # cluster kind + registry + stockage S3 (SeaweedFS) + MLflow
make pf          # accès depuis le poste : S3 :8333, filer :8888, MLflow :5000
uv sync          # environnement Python du cours (Python 3.12)
```

Puis suivez le [Lab 0](labs/m0-setup/README.md) jusqu'au bout : `make check-m0` n'est vert
qu'une fois toutes ses étapes faites (bucket de test, smoke tests, premier commit).

Prérequis : Docker, kind, kubectl, helm, k9s, uv, git (installés au Lab 0).
**16 Go de RAM requis** à partir du Lab 2 (8 Go suffisent pour les Labs 0 et 1) : sinon,
prévenez l'enseignant dès la première séance (poste de l'école, VM, ou binôme équipé).

## Contenu

| Dossier | Rôle |
|---|---|
| `labs/` | Énoncés des 10 labs (0 à 9) et du mini-projet, scripts `check.sh` ([sommaire](labs/README.md)) |
| `infra/` | Installation des briques (`versions.env` = versions de référence) |
| `dataset.yaml`, `src/` | Contrat de données et code socle (credit scoring par défaut) |
| `docs/` | Gabarits du mini-projet : journal, ADR, dataset card, rapport, soutenance, syllabus |
| `rag/` | Projet Python isolé du Lab 9 (LLMOps) |
| `tools/` | Générateur PDF des énoncés, vérificateur énoncé ↔ fichiers |

Le reste (pipelines, API, manifests, monitoring…) est créé par vous, lab après lab.

## Le mini-projet en bref

Socle vérifié par `make check-m0` … `make check-m8` + une **extension personnelle** par étudiant
+ soutenance de 25 minutes avec **défi en direct**. Jalons : J0 (fin S3), J1 (fin S8),
J2 (fin S11), tag `final` 48 h avant la soutenance. Tout est dans
[`labs/m10-capstone/README.md`](labs/m10-capstone/README.md).

> [!TIP]
> Au jalon J1, remplacez ce README par celui de votre projet (le sommaire du cours reste dans
> `labs/README.md`).

## Signaler une erreur

Ouvrez une *issue* sur le repo du cours (`mlops-itbs-2026/mlops-cours-2026`) ; les corrections par
pull request sont bienvenues, en particulier pour le troubleshooting et les versions d'outils.
