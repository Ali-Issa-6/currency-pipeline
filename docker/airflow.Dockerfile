# Airflow image with the egp_pipeline package installed.
# Build: docker compose build   (or: just build)
ARG AIRFLOW_VERSION=3.4.0
ARG PYTHON_VERSION=3.12
FROM apache/airflow:${AIRFLOW_VERSION}-python${PYTHON_VERSION}

ARG AIRFLOW_VERSION
ARG PYTHON_VERSION

# Install against Airflow's constraints so our dependencies never move Airflow's.
COPY --chown=airflow:root pyproject.toml README.md /opt/egp_pipeline/
COPY --chown=airflow:root src /opt/egp_pipeline/src
RUN pip install --no-cache-dir /opt/egp_pipeline \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"
