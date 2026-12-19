# Image dediee a l'extension HPO
FROM localhost:5001/scoring-pipeline:1.4.0

WORKDIR /app

# Dependances Optuna
RUN pip install --no-cache-dir \
    optuna==4.9.0 \
    "psycopg[binary]>=3.2,<4" \
    kfp==2.17.0

# Code de l'extension
COPY hpo/ hpo/

# Configuration versionnee
COPY params.yaml params.yaml

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "hpo.search", "--help"]
