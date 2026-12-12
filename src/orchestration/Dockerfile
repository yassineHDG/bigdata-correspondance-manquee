FROM eclipse-temurin:17.0.17_10-jre AS java
FROM apache/airflow:3.4.0-python3.12

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/vols-venv /opt/airflow/runtime \
    && chown -R airflow:0 /opt/vols-venv /opt/airflow/runtime \
    && chmod g+w /opt/airflow/runtime
USER airflow
ENV GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0=/opt/vols
COPY requirements-ingestion.txt requirements-silver.txt requirements-ml.txt /tmp/vols-requirements/
RUN python -m venv /opt/vols-venv \
    && /opt/vols-venv/bin/pip install --no-cache-dir pytest==9.2.0 \
       -r /tmp/vols-requirements/requirements-silver.txt -r /tmp/vols-requirements/requirements-ml.txt

COPY --from=java /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk
RUN python -m pip install --no-cache-dir --target /home/airflow/.airflow-test pytest==9.2.0

# Spark 3.5's ML module imports distutils, which Python 3.12 no longer bundles.
RUN /opt/vols-venv/bin/pip install --no-cache-dir setuptools==80.9.0

# Spark's launcher uses ps to detect the current shell.
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends procps \
    && rm -rf /var/lib/apt/lists/*
USER airflow
