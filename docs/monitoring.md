# Monitoring Grafana (phase 5, lot 3)

Le profil Compose `monitoring` ajoute un exportateur Kafka, Prometheus et Grafana. Le tableau « Vols - flux de démonstration » est provisionné automatiquement.

```powershell
docker compose --profile kafka --profile monitoring up -d
```

Grafana : http://127.0.0.1:3000 (utilisateur `admin`, mot de passe `GRAFANA_ADMIN_PASSWORD`, `admin` par défaut en local uniquement).

## Ce que le tableau montre

- Broker Kafka en ligne, messages des topics `vols` et `alertes`, débit par topic (exportateur Kafka).
- Débit d'entrée et de traitement du job Spark Structured Streaming et état de sa cible Prometheus.

## Job Spark

`src/ml/scoring_streaming.py` publie ses métriques sur `http://127.0.0.1:4040/metrics/prometheus` tant que le job tourne sur l'hôte. Prometheus le lit via `host.docker.internal:4040`. Sans job actif, le panneau « Job Spark joignable » affiche 0, ce qui est normal.

## Limites

- Les noms des séries Spark Structured Streaming n'ont pas été vérifiés sur un job réel : les panneaux Spark utilisent une expression régulière sur `metrics_vols_driver_spark_streaming_*`. À confirmer lors de la recette.
- Les alertes émises sont le décalage du topic `alertes`, pas un compteur applicatif.
