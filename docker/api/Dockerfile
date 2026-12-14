FROM python:3.12-slim
WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY api ./api
COPY config/model_importance_v1.json ./config/model_importance_v1.json
COPY config/thresholds.yaml ./config/thresholds.yaml
COPY config/model_validation_v1.json ./config/model_validation_v1.json
RUN useradd --system --uid 10001 vols
USER vols
# The data folder is mounted read-only at /data; nothing is baked into the image.
ENV VOLS_API_DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
