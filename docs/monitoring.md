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

`src/ml/scoring_streaming.py` publie ses métriques Prometheus sur le port 4040 de son interface Spark (`/metrics/prometheus`, avec redirection vers la barre finale que Prometheus suit). Le job nomme sa requête `vols_scoring` : les panneaux lisent `metrics_vols_driver_spark_streaming_vols_scoring_inputRate_total_Value` et `..._processingRate_total_Value`.

Prometheus lit la cible définie par `SPARK_METRICS_TARGET` (`hôte:port`, par défaut `host.docker.internal:4040`). Le service `prometheus` la substitue dans `monitoring/prometheus.yml` au démarrage : redémarrer `prometheus` après l'avoir changée. Sans job actif, le panneau « Job Spark joignable » affiche 0, ce qui est normal.

Deux topologies ont été essayées, chacune avec un job Spark Structured Streaming réel utilisant `create_spark` (source `rate`, sortie console, requête `vols_scoring`) :

| Topologie | Réglage | Preuve (API Prometheus) |
| --- | --- | --- |
| Spark sur l'hôte (Docker Desktop) : le job publie le port 4040 sur l'hôte | défaut, rien à définir | cible `http://host.docker.internal:4040/metrics/prometheus` en `up`, `up{job="spark-streaming"}` à 1, séries `inputRate_total_Value` (5,0) et `processingRate_total_Value` |
| Spark dans un conteneur du même réseau Compose | `SPARK_METRICS_TARGET=<nom du conteneur>:4040` | cible `http://vols-net-spark:4040/metrics/prometheus` en `up`, mêmes séries |

```powershell
# Conteneur sur le réseau Compose (le nom du réseau est <projet>_default)
$env:SPARK_METRICS_TARGET = "vols-net-spark:4040"
docker compose --profile kafka --profile monitoring up -d prometheus
```

Ces essais ont tourné sous Windows avec Docker Desktop : le job « hôte » était un conteneur qui publie son port 4040 sur l'hôte, car Spark Structured Streaming ne démarre pas directement sous Windows sans `winutils`. Le cas Spark lancé dans WSL n'a pas pu être reproduit ici (aucune distribution WSL) : si Prometheus affiche `connection refused` sur `host.docker.internal:4040` alors que Spark répond depuis WSL, le port n'est pas atteignable depuis les conteneurs par l'adresse de l'hôte Windows. Dans ce cas, définir `SPARK_METRICS_TARGET=<adresse WSL>:4040` (`hostname -I` dans WSL) ; cette variante est à confirmer chez A.

## Limites

- Les noms des séries Spark ont été observés sur un job Structured Streaming réel (Kafka vers console, Spark 3.5.3 dans l'image `vols-airflow`) avec la même configuration `create_spark`. Le job de scoring complet (Silver, modèle, Gold complète) reste à valider sur la machine de recette.
- Les alertes émises sont le décalage du topic `alertes`, pas un compteur applicatif.

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Ce qui est déjà validé en local : pile Compose, source et tableau provisionnés, séries Kafka, séries Spark lues sur un vrai job (deux topologies, voir plus haut).

Le rejeu, le scoring et les alertes s'exécutent tous sur la racine du run Airflow de la recette : `data/airflow/runs/<hash>/`, où `<hash>` est les 24 premiers caractères du SHA-256 du `run_id` (affiché par la tâche `preflight` : `Batch run directory: ...`). Cette racine contient le Silver et la Gold du run, et reçoit les tables `gold/connection_scores` et `gold/connection_alerts`. Ne pas utiliser `--data-dir data`.

Sous WSL, depuis la racine du dépôt, avec un broker dont les topics sont vides (projet Compose dédié) :

```sh
RUN="$PWD/data/airflow/runs/<hash>"
export MLFLOW_TRACKING_URI="<registre de A>"
export COMPOSE_PROJECT_NAME="vols-recette-$(date +%s)"
docker compose --profile kafka --profile monitoring up -d --wait
docker compose --profile kafka run --rm kafka-init
python -B -m src.ingestion.kafka_replay_producer --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --start 2024-07-01T12:00:00Z --end 2024-07-01T12:05:00Z --speed 60 --spark-memory 2g
python -B -m src.ml.scoring_streaming --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092
python -B -m src.alerting.publish_alerts --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092
```

Le scoring et la publication des alertes tournent en continu : les laisser actifs pendant le rejeu, puis les arrêter. Avec `--available-now`, ils traitent l'existant et s'arrêtent, mais Prometheus ne verra alors le job que quelques secondes. Régler `SPARK_METRICS_TARGET` selon la topologie avant de démarrer `prometheus`.

Résultats attendus :

- Cible Prometheus `spark-streaming` à `up` pendant le job (Status > Targets).
- Séries `..._vols_scoring_inputRate_total_Value` et `..._processingRate_total_Value` non nulles pendant le rejeu.
- Tableau « Vols - flux de démonstration » : débit des topics `vols` et `alertes`, broker à 1, job joignable à 1.
- Sur un topic `alertes` initialement vide, l'offset final du topic (panneau « Alertes émises », ou `sum(kafka_topic_partition_current_offset{topic="alertes"})`) est égal au nombre de lignes de la table Delta `$RUN/gold/connection_alerts`. Une reprise après arrêt ne doit pas le dépasser.

Reste à vérifier : le job de scoring sur la Gold complète du run, l'égalité de l'offset des alertes et du compte Delta, et le tableau sur un rejeu long.
