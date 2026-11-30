#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-scoring}"
ISVC="${1:-${ISVC:-scoring-model}}"
SERVICE="${SERVICE:-${ISVC}-predictor}"
INTERVAL="${INTERVAL:-2}"

while true; do
  echo "===== $(date '+%Y-%m-%d %H:%M:%S') ====="

  echo "===== INFERENCESERVICE ====="
  kubectl get isvc "$ISVC" -n "$NAMESPACE" || true

  echo "===== AUTOSCALING KNATIVE ====="
  kubectl get kpa -n "$NAMESPACE" || true

  echo "===== PODS ====="
  kubectl get pods -n "$NAMESPACE" \
    -l "serving.knative.dev/service=$SERVICE" \
    -o wide || true

  echo "===== CPU ET MEMOIRE ====="
  kubectl top pods -n "$NAMESPACE" \
    -l "serving.knative.dev/service=$SERVICE" \
    --containers || true

  sleep "$INTERVAL"
done
