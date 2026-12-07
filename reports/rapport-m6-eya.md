# Rapport — Lab 6 : CI/CD/CT de bout en bout

Binôme : Eya & Ons · Dépôt : `OnsElfekih/mlops-cours-2026` (branche `eya/m6-cicd`) ·
Dataset : `german-credit` · Image en prod à la fin du lab : `localhost:5001/scoring-api:2.1.69` ·
`@champion` : v14

> **Mode d'exécution : GitOps local (étape 2.4, « Alternative locale »).** Le dépôt GitHub est
> commun au binôme : les outils du lab (job `deploy-staging`, `gitops … --push`, bot de
> ré-entraînement) auraient poussé des commits directement sur le `main` partagé. Pour faire
> tout le lab sur mon poste sans toucher à `main`, Argo CD lit un dépôt Git servi **dans le
> cluster** (`git-server`, namespace `gitops-e2e`, remote `local`) ; `gitops local-ci` joue le
> rôle des jobs `build` + `deploy-staging` (image poussée sur `localhost:5001` au lieu de GHCR) ;
> `GITOPS_REMOTE=local`, `CT_LOCAL_CI=1`. Le workflow `.github/workflows/ci.yml` est écrit et
> ses jobs ont été rejoués en local (voir 3.1) ; le workflow a aussi réussi sur la
> PR #22 (run CI scoring n° 1). `k8s/argocd-app.yaml` pointe sur le dépôt de l'équipe (sed de l'étape 4.2) ;
> seule la copie appliquée sur mon cluster pointe sur `git://git-server.gitops-e2e…`.

## 1. Architecture

```text
                       ┌──────────────── poste (laptop) ─────────────────┐
  dev ── git commit ──►│ branche eya/m6-cicd ── git push local ──┐       │
                       │                                          ▼       │
                       │  gitops local-ci  ── docker push ──► registry    │
                       │  (≙ jobs build + deploy-staging)     localhost:5001
                       │        └── commit newTag ──► git-server (dans kind)
                       │                                 main  ▲   │      │
                       │  webhook CT :8095  ◄── POST /drift ── │   │      │
                       │   (trigger_ct serve)   (Evidently)    │   │ tire │
                       │     │ submit             detect ──────┘   │ /60 s│
                       │     ▼                                      ▼      │
  ┌───────────── cluster kind mlops-lab ────────────────────────────────────┐
  │ KFP ct-pipeline ──► MLflow (@challenger → gate → @champion)             │
  │   ingest → validate (GX) → prepare → train → evaluate → register → gate │
  │                                                                         │
  │ Argo CD ── applique ──► scoring-staging : ISVC scoring-model (0..1 pod) │
  │          (selfHeal)  └► scoring         : ISVC scoring-model (canary)   │
  │                          ▲ tire l'image depuis localhost:5001           │
  └─────────────────────────────────────────────────────────────────────────┘
```

| Flèche | Qui pousse | Qui tire |
|---|---|---|
| Code → Git | moi (`git push local`), à la fin du lab `git push origin eya/m6-cicd` | Argo CD (git-server, toutes les 60 s) |
| Image | `gitops local-ci` (`docker push localhost:5001`) — sur GitHub : job `build` → GHCR | nœuds kind / Knative (résolution du digest) |
| Tag de staging | `gitops local-ci` (commit `gitops(staging): …`) — sur GitHub : job `deploy-staging` | Argo CD → ISVC `scoring-staging` |
| Événement de dérive | `trigger_ct detect` (rapport Evidently, lot + rapport dans MLflow `scoring-drift`) | webhook CT (jeton, seuil 10 %) |
| Ré-entraînement | webhook → API KFP (`ct-pipeline`, expérience `scoring-ct`) | pods KFP (image `scoring-pipeline:1.4.0`) |
| Modèle | gate KFP → alias `@champion` MLflow ; bot → commit `packaging/model/` | `gitops local-ci` (l'image contient le modèle) |
| Prod | bot / moi : commits `gitops(prod): canary|promote` (`canary.yaml`) | Argo CD → ISVC `scoring` (`canaryTrafficPercent`) |

La CI ne touche jamais au cluster et le pipeline CT ne patche jamais l'InferenceService : tout
changement de ce qui tourne passe par un commit, qu'Argo CD applique (un `kubectl patch` à 50 %
a été annulé en moins de 5 s, étape 4.4).

## 2. Temps du cycle

Démo de l'étape 9 (webhook en mode automatique, `CT_LOCAL_CI=1`, `CT_COOLDOWN_SECONDS=0`).
Horodatages : `git log --format='%ci %s' local/main`, API KFP (`created_at`/`finished_at`),
journal du webhook. Lot récent : variables continues × 1,5.

| Étape | Début | Fin | Durée |
|---|---|---|---|
| Dérive détectée → run KFP lancé | 20:45:29 (`detect`) | 20:45:34 (run créé) | 5 s |
| Pipeline CT (ingest → gate) | 20:45:34 | 20:49:05 | 3 min 31 s |
| Commit du modèle → image publiée (local-ci) | 20:49:14 (`ct: scoring-model v14`) | 20:49:15 (`gitops(staging) …:2.1.69`) | ≈ 10 s (couches en cache) |
| Image publiée → staging servi (+ vérif. `/version`, `/predict`) | 20:49:15 | 20:51:33 (commit du canary) | 2 min 18 s |
| Canary 10 % → promotion 100 % (analyse naïve, 50 prédictions) | 20:51:33 | 20:53:34 (`promote 100% 2.1.69`) | 2 min 01 s |
| **Cycle complet** | **20:45:29** | **20:53:34** | **8 min 05 s** |

Dans le pipeline, chaque composant ne travaille que ≈ 20 s ; le reste (≈ 10 s entre deux
composants) est l'ordonnancement KFP (pods driver + executor). **L'étape qui domine** est donc
le pipeline CT (≈ 45 %), puis les deux attentes de synchronisation Argo CD (staging, puis
prod : réconciliation toutes les 60 s + démarrage de la révision Knative).

Pour raccourcir : webhook Git → Argo CD (synchronisation immédiate au lieu du sondage à 60 s) ;
fusionner les composants légers du pipeline (ingest + validate, register + gate) ; garder un
pod de staging chaud (`minReplicas: 1`) pour éviter le démarrage à froid. Sur GitHub, le
build réel (6 à 9 min au premier run, 2 à 4 min ensuite selon le lab) dominerait : c'est le
cache `type=gha` des couches Docker qui compte le plus.

**Premier essai (× 2, comme dans l'énoncé) : arrêté par le contrat de données.** Le run
`ct-evidently-drift-20261206-204331` a échoué à `validate-data` en 1 min 10 s : la suite
Great Expectations du Lab 3 (`scoring_contract`, 67 vérifications) a refusé le lot (2 échecs :
`expect_column_values_to_be_between(duration)` et `(age)` — des âges doublés dépassent la plage
du contrat). Rien n'a été entraîné, enregistré ni déployé. C'est le comportement voulu : le
durcissement de `validate_data` au Lab 3 profite au CT sans changement de code. La démo a été
rejouée avec × 1,5, qui reste dans le contrat.

## 3. Gates et décisions

**Gate de promotion (KFP, `promotion-gate`)** — règles : `roc_auc ≥ 0,7` (`promotion_threshold`
de `dataset.yaml`) ET coût métier du challenger ≤ celui du champion, chacun évalué **sur le lot
récent**, à son propre seuil de décision.

| Run | Challenger | Champion (sur le lot récent) | Décision |
|---|---|---|---|
| Étape 7 (× 1,5, `CT_AUTO_RELEASE=0`) | v13 : roc_auc 0,8094, coût 108 | v12 : roc_auc 0,8050, coût **124** | **PROMUE** (v13 `@champion`, `previous_champion=12`) |
| Étape 9 essai 1 (× 2) | — | — | arrêté à `validate-data` (contrat GX) |
| Étape 9 essai 2 (× 1,5, automatique) | v14 : roc_auc 0,8094, coût 108 | v13 : roc_auc 0,8094, coût 108 | **PROMUE** (égalité : la règle est `≤`) |

Le champion v12, appris sur l'ancienne population, coûte 124 sur les données récentes ; le
modèle ré-entraîné retrouve 108, le coût du Lab 1. Au second run, v13 avait déjà été appris
sur le même type de lot : v14 est équivalent et passe la gate sur l'égalité (voir 4).

**Canary** (KServe, `canaryTrafficPercent`, piloté par `k8s/overlays/prod/canary.yaml`) :

| Commit | Trafic (ancienne / nouvelle révision) | Mesure |
|---|---|---|
| `gitops(prod): canary 10% 2.1.63` (étape 8.2, à la main) | 90 / 10 | 200 requêtes : 178 × 2.0.0, 22 × 2.1.63 |
| `gitops(prod): canary 0% 2.1.63` (retour arrière) | 100 / 0 | 100 × 2.0.0 |
| `gitops(prod): canary 10% 2.1.63` | 90 / 10 | 89 / 11 |
| `gitops(prod): promote 100% 2.1.63` | 0 / 100 | 100 × 2.1.63 |
| `gitops(prod): canary 10% 2.1.69` (bot, étape 9) | 90 / 10 | analyse naïve : 50 prédictions sans erreur |
| `gitops(prod): promote 100% 2.1.69` (bot) | 0 / 100 | 100 × `{"version":"2.1.69","model_version":"14"}` |

Le retour arrière a été fait avec `canary 0` et non `gitops rollback`, qui aurait aussi remis
`@champion` sur la version précédente dans MLflow. `git log --oneline -- k8s/overlays/prod`
raconte toute l'histoire de la prod.

## 4. Points d'attention

- **Webhook** : jeton obligatoire (`CT_WEBHOOK_TOKEN`, 401 sans jeton, vérifié), rangé dans
  `.env` (ignoré par Git) ; écoute sur `127.0.0.1` seulement ; un seul run à la fois et 10 min
  entre deux (désactivé pour la démo avec `CT_COOLDOWN_SECONDS=0`). Le bot pousse avec mes
  droits Git : en vrai, un jeton dédié, limité au dépôt.
- **Gate automatique sur le CT** : la gate refuse un modèle sous le seuil ou plus coûteux,
  le contrat GX refuse un lot hors plage (essai × 2), la prod ne reçoit d'abord que 10 %. Mais
  la règle de coût en `≤` promeut un modèle **équivalent** (v14 = v13) : chaque dérive
  crée une version, une image et un déploiement sans gain. Il faudrait exiger un gain minimal
  ou ne pas redéployer à métriques égales. Pour un modèle de crédit (haut risque, AI Act), une
  validation humaine s'impose : le bot ouvrirait une PR au lieu de pousser sur `main`.
- **Analyse du canary naïve** : 50 prédictions sans erreur, pas de comparaison de métriques
  (latence, distribution des scores) : c'est l'objet du Lab 7.
- **Retour arrière** : trafic (`canary 0`, instantané, la révision précédente reste chaude),
  modèle (`@champion` ← `previous_champion`, noté par la gate), Git (`git revert` d'un commit
  `gitops(prod)`). Les trois doivent rester cohérents : `gitops rollback` fait les deux premiers.
- **Secrets** : jeton du webhook et identifiants S3/MLflow dans `.env` sur le poste ; aucun
  secret dans Git ni dans la CI (le `GITHUB_TOKEN` suffit pour GHCR). Le dépôt `git-server` du
  cluster est en lecture/écriture anonyme : acceptable seulement sur un cluster de TP.
- **Observé pendant le lab** : `kubectl get applications` renvoie la ressource Kubeflow
  homonyme (`applications.app.k8s.io`) : utiliser `applications.argoproj.io`. Le starter
  `git-server.yaml` utilise `alpine/git:v2.52.0`, qui ne contient pas `git daemon` (paquet
  `git-daemon` à installer au démarrage du conteneur). Le dépôt du `git-server` est en
  `emptyDir` : il disparaît si le pod redémarre (re-pousser la branche).

## 5. Différences avec la prod

- **Dépôt et CI réels** : GitHub Actions + GHCR (package public ou `imagePullSecrets`) au lieu
  de `local-ci` + `localhost:5001` ; webhook GitHub → Argo CD pour une synchronisation immédiate.
- **Bot dans le cluster** : webhook en Deployment, identité dédiée (GitHub App limitée au dépôt),
  plutôt qu'un processus sur un poste avec les droits d'un développeur.
- **PR plutôt que commit direct** pour les mises en production du bot, avec le rapport de la
  gate en description ; branche `main` protégée, contournement autorisé au seul bot de staging.
- **Secrets managés** (External Secrets / Vault, Lab 8) au lieu de `.env`.
- **Environnements séparés** : clusters (ou au moins projets Argo CD et RBAC) distincts pour
  staging et prod ; ici, deux namespaces d'un même cluster kind.
- **Données réellement récentes et étiquetées** : ici le lot est simulé (variables × 1,5) et
  étiqueté d'avance ; en vrai, les étiquettes arrivent avec retard (défauts de paiement).
- **Analyse du canary par métriques** (Prometheus, Lab 7), promotion progressive 10 → 50 → 100 %.
- **Audit et traçabilité** : chaque commit `ct:` / `gitops(prod):` est relié au run KFP, à la
  version MLflow et au SHA construit ; à compléter par une signature des images et des commits.
- **Modèle dans Git** : acceptable pour 11 ko ; au-delà, Git LFS ou `storageUri` KServe.

## 6. Références et éléments de preuve

Ce rapport décrit l'exécution d'Eya sur `eya/m6-cicd` (commit `2dab7b0`). Les captures d'écran évoquées pendant le lab ne sont pas incluses dans ce dépôt.

Éléments traçables dans le dépôt et le cluster utilisé pour cette exécution :

- Run KFP CT : `ct-evidently-drift-20261206-204534`, terminé avec succès selon le journal du lab.
- Promotion MLflow : champion v14, run `46508ea5f6e143748bf6dfd11d90a8a6`.
- Déploiement local : image `localhost:5001/scoring-api:2.1.69`, canary puis promotion à 100 %.
- Les mesures décrites ici sont celles de l'exécution locale d'Eya ; elles ne prouvent pas que ces services sont encore actifs.

