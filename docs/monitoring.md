# Monitoring Grafana (phase 5, lot 3)

Le profil Compose `monitoring` ajoute un exportateur Kafka, Prometheus et Grafana. Le tableau « Vols - flux de démonstration » est provisionné automatiquement.

```powershell
docker compose --profile kafka --profile monitoring up -d
```

Les deux profils sont nécessaires : `monitoring` seul échoue, car l'exportateur dépend du service `kafka`.

Grafana : http://127.0.0.1:3000 (utilisateur `admin`, mot de passe `GRAFANA_ADMIN_PASSWORD`, `admin` par défaut en local uniquement).

## Ce que le tableau montre

- Broker Kafka en ligne, messages des topics `vols` et `alertes`, débit par topic (exportateur Kafka).
- Débit d'entrée et de traitement du job Spark Structured Streaming et état de sa cible Prometheus.

## Job Spark

`src/ml/scoring_streaming.py` publie ses métriques sur `http://127.0.0.1:4040/metrics/prometheus` tant que le job tourne sur l'hôte. Prometheus le lit via `host.docker.internal:4040`. Spark redirige vers `/metrics/prometheus/` (avec barre finale) ; Prometheus suit la redirection. Sans job actif, le panneau « Job Spark joignable » affiche 0, ce qui est normal.

Le job nomme sa requête `vols_scoring`. Les panneaux lisent donc `metrics_vols_driver_spark_streaming_vols_scoring_inputRate_total_Value` et `..._processingRate_total_Value`.

## Limites

- Les noms des séries Spark ont été observés sur un job Structured Streaming réel (Kafka vers console, Spark 3.5.3 dans l'image `vols-airflow`) avec la même configuration `create_spark`. Le job de scoring complet (Silver, modèle, Gold complète) reste à valider sur la machine de recette.
- Les alertes émises sont le décalage du topic `alertes`, pas un compteur applicatif.

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Ce qui est déjà validé en local : pile Compose, source et tableau provisionnés, séries Kafka, séries Spark Structured Streaming lues sur un vrai job (Kafka vers console) avec `create_spark`.

À valider avec le job de scoring et la Gold complète :

```powershell
docker compose --profile kafka --profile monitoring up -d --wait
# puis le rejeu de démonstration : voir docs/demo-phase4.md (src.ingestion.kafka_replay_producer)
python -m src.ml.scoring_streaming --data-dir data
```

Résultats attendus :

- Cible Prometheus `spark-streaming` à `up` (Status > Targets, port 4040 de l'hôte).
- Les séries `metrics_vols_driver_spark_streaming_vols_scoring_inputRate_total_Value` et `..._processingRate_total_Value` existent et sont non nulles pendant le rejeu.
- Le tableau « Vols - flux de démonstration » montre le débit des topics `vols` et `alertes`, un broker à 1 et un job joignable à 1.
- Après le rejeu, l'offset du topic `alertes` égale le nombre d'alertes du run, comparé à la table Delta des alertes.

Reste à vérifier : le job de scoring sous Linux avec la Gold complète, le nombre d'alertes publié par rapport à la Delta, et le comportement du tableau sur un rejeu long.
