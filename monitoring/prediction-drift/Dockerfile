# Fichier : monitoring/prediction-drift/Dockerfile
# Image du job drift-predictions (CronJob). Contexte de build = RACINE du repo :
#   docker build -f monitoring/prediction-drift/Dockerfile \
#     -t localhost:5001/scoring-prediction-drift:1.0.0 .
# Elle embarque config.yaml (seuils), baseline.json (référence du modèle) et dataset.yaml.

FROM python:3.12-slim AS builder
WORKDIR /build
COPY monitoring/prediction-drift/requirements.txt .
RUN pip install --no-cache-dir --timeout 120 --retries 10 --target=/deps -r requirements.txt

FROM python:3.12-slim AS runtime
RUN groupadd --gid 10001 ml \
    && useradd --uid 10001 --gid ml --no-create-home --shell /usr/sbin/nologin ml
WORKDIR /app
COPY --from=builder /deps /deps
ENV PYTHONPATH=/deps \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DO_NOT_TRACK=1 \
    HOME=/tmp
COPY dataset.yaml ./
COPY monitoring/prediction-drift/pred_drift.py monitoring/prediction-drift/job.py \
     monitoring/prediction-drift/config.yaml monitoring/prediction-drift/baseline.json \
     monitoring/prediction-drift/
USER 10001:10001
CMD ["python", "monitoring/prediction-drift/job.py"]
