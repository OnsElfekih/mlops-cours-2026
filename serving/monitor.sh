#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-scoring}"
SERVICE="${SERVICE:-scoring-model-predictor}"
INTERVAL="${INTERVAL:-2}"

while true; do
  echo "===== $(date '+%Y-%m-%d %H:%M:%S') ====="

  kubectl get kpa -n "$NAMESPACE" 2>&1 || true

  kubectl get pods -n "$NAMESPACE" \
    -l "serving.knative.dev/service=$SERVICE" \
    -o wide 2>&1 || true

  sleep "$INTERVAL"
done
