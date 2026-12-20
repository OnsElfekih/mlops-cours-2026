#!/usr/bin/env bash
# =============================================================================
# Fichier : monitoring/prediction-drift/verify.sh
# Vérification rejouable de l'extension drift-predictions, depuis la racine du repo :
#   ./monitoring/prediction-drift/verify.sh            # démo locale + état du cluster
#   PUSH_DEMO=1 ./monitoring/prediction-drift/verify.sh  # + alertes rouges dans le cluster
#   CLEANUP=1 ./monitoring/prediction-drift/verify.sh    # retire les métriques de démo
#
# Démo locale : l'API du repo (packaging/) tourne sur le poste, le simulateur lui envoie des
# demandes, le job lit son journal. 1) trafic normal : aucune alerte ; 2) dérive des
# features + changement du monde : alerte « drift des prédictions » tout de suite, vérité
# terrain encore en attente ; 3) les labels arrivent : « performance dégradée ».
# Avec PUSH_DEMO=1, les métriques de la démo vont au Pushgateway du cluster
# (job=scoring-prediction-drift-demo) : les deux alertes passent au rouge dans
# Prometheus/Alertmanager et le dashboard Grafana scoring-prediction-drift.
# Code retour = nombre de vérifications en échec.
# =============================================================================
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
# shellcheck disable=SC1091
source infra/versions.env
CTX="kind-${KIND_CLUSTER_NAME}"
MON_NS=${MON_NS:-monitoring}
PORT=${PORT:-8077}
DELAY_MIN=${DELAY_MIN:-1}  # retard des labels (minutes) : la démo attend ce délai
PY=.venv/bin/python
[ -x "$PY" ] || PY="uv run --no-sync python"
PROM="/api/v1/namespaces/${MON_NS}/services/http:kube-prom-stack-kube-prome-prometheus:9090/proxy"
PGW_SVC=prometheus-pushgateway
FAILS=0
TOTAL=0
k() { timeout 30 kubectl --context "$CTX" "$@"; }

check() {
  local label=$1
  shift
  TOTAL=$((TOTAL + 1))
  if "$@" >/dev/null 2>&1; then echo "✅ ${label}"; else
    echo "❌ ${label}"
    FAILS=$((FAILS + 1))
  fi
}

if [ "${CLEANUP:-0}" = 1 ]; then
  kubectl --context "$CTX" -n "$MON_NS" port-forward "svc/${PGW_SVC}" 19091:9091 >/dev/null 2>&1 &
  PF=$!
  sleep 3
  curl -s -X DELETE localhost:19091/metrics/job/scoring-prediction-drift-demo && echo "Métriques de démo retirées."
  kill $PF
  exit 0
fi

WORK=$(mktemp -d)
cleanup() {
  [ -n "${API_PID:-}" ] && kill "$API_PID" 2>/dev/null
  [ -n "${PF:-}" ] && kill "$PF" 2>/dev/null
  rm -rf "$WORK"
}
trap cleanup EXIT

PUSH=""
if [ "${PUSH_DEMO:-0}" = 1 ]; then
  kubectl --context "$CTX" -n "$MON_NS" port-forward "svc/${PGW_SVC}" 19091:9091 >/dev/null 2>&1 &
  PF=$!
  for _ in $(seq 15); do curl -sf localhost:19091/-/ready >/dev/null && break; sleep 1; done
  PUSH=localhost:19091
fi

if curl -s "localhost:$PORT" >/dev/null 2>&1; then
  echo "Port $PORT déjà utilisé : PORT=<autre> $0"
  exit 1
fi
echo "== Démo locale (API sur :$PORT, fichiers dans $WORK)"
(cd packaging && MODEL_PATH="$PWD/model/model.onnx" exec ../.venv/bin/uvicorn app.serve:app \
  --port "$PORT" --log-level warning) >"$WORK/api.log" 2>&1 &
API_PID=$!
for _ in $(seq 30); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 1; done

sim() { $PY monitoring/prediction-drift/simulate_ground_truth.py --url "http://localhost:$PORT" \
  --host-header "" --labels-uri "$WORK/labels" "$@"; }
run_job() {
  PREDICTIONS_PATH="$WORK/api.log" ARCHIVE_URI="$WORK/archive" LABELS_URI="$WORK/labels" \
    REPORTS_URI="$WORK/reports" PUSHGATEWAY_URL="$PUSH" PUSH_JOB=scoring-prediction-drift-demo \
    $PY monitoring/prediction-drift/job.py | tee "$WORK/job.out"
}
out_has() { grep -q -- "$1" "$WORK/job.out"; }
out_lacks() { ! grep -q -- "$1" "$WORK/job.out"; }

echo "-- 1. trafic normal, labels immédiats"
sim --n 600 --delay-min 0 --delay-max 0 && run_job
check "Trafic normal : pas de drift des prédictions" out_has "-> ok"
check "Trafic normal : performance non dégradée" out_lacks "DÉGRADÉ"

echo "-- 2. dérive des features + changement du monde, labels dans ${DELAY_MIN} min"
kill "$API_PID"
wait "$API_PID" 2>/dev/null
rm -rf "$WORK/labels" "$WORK/archive"
(cd packaging && MODEL_PATH="$PWD/model/model.onnx" exec ../.venv/bin/uvicorn app.serve:app \
  --port "$PORT" --log-level warning) >"$WORK/api.log" 2>&1 &
API_PID=$!
for _ in $(seq 30); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 1; done
sim --n 600 --mode drift --concept-drift 0.4 --delay-min "$DELAY_MIN" --delay-max "$DELAY_MIN" && run_job
check "Dérive : alerte drift des prédictions immédiate" out_has "-> drift"
check "Dérive : vérité terrain encore en attente" out_has "en attente"

echo "-- 3. attente de l'arrivée des labels (${DELAY_MIN} min)"
sleep "$(awk "BEGIN{print $DELAY_MIN*60+5}")"
run_job
check "Labels arrivés : performance dégradée confirmée" out_has "DÉGRADÉ"

if [ -n "$PUSH" ]; then
  echo "-- alertes dans le cluster (évaluation toutes les 30 s, for: 1m)"
  firing() {
    k get --raw "${PROM}/api/v1/alerts" | $PY -c 'import json, sys
alerts = json.load(sys.stdin)["data"]["alerts"]
sys.exit(not any(a["labels"]["alertname"] == sys.argv[1] and a["state"] == "firing" for a in alerts))' "$1"
  }
  for _ in $(seq 24); do firing ScoringPerformanceDegraded && break; sleep 10; done
  check "Prometheus : ScoringPredictionDrift firing" firing ScoringPredictionDrift
  check "Prometheus : ScoringPerformanceDegraded firing" firing ScoringPerformanceDegraded
  echo "   (CLEANUP=1 $0 pour retirer les métriques de démo)"
fi

echo "== Cluster"
check "PrometheusRule scoring-prediction-drift chargée" \
  k get prometheusrule -n "$MON_NS" scoring-prediction-drift
dashboard_ok() { k get cm -n "$MON_NS" scoring-dashboards -o jsonpath='{.data}' | grep -q scoring-prediction-drift; }
job_ok() {
  [ -n "$(k get pods -n "$MON_NS" -l app=scoring-prediction-drift \
    --field-selector=status.phase=Succeeded -o name)" ]
}
metrics_ok() {
  k get --raw "${PROM}/api/v1/query?query=ml_prediction_drift_last_run_timestamp_seconds" |
    grep -q '"job":"scoring-prediction-drift"'
}
check "Dashboard scoring-prediction-drift dans la ConfigMap Grafana" dashboard_ok
check "CronJob scoring-prediction-drift : au moins une exécution réussie" job_ok
check "Métriques du job dans Prometheus" metrics_ok

echo
echo "Résultat : $((TOTAL - FAILS))/${TOTAL} vérifications OK"
exit "$FAILS"
