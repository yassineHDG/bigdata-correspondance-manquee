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

Prometheus lit la cible définie par `SPARK_METRICS_TARGET` (`hôte:port`, par défaut `host.docker.internal:4040`). Le service `prometheus` la substitue dans `monitoring/prometheus.yml` au démarrage, et seulement alors : après tout changement de `SPARK_METRICS_TARGET`, **recréer le conteneur Prometheus** (un simple redémarrage ou un `up -d` sans changement de configuration peut garder l'ancienne valeur).

```powershell
$env:SPARK_METRICS_TARGET = "<service>:4040"
docker compose --profile kafka --profile monitoring up -d --force-recreate prometheus
```

Sans job actif, le panneau « Job Spark joignable » affiche 0, ce qui est normal.

### Chemin de démo supporté : Spark dans un conteneur du réseau Compose

Le job de scoring tourne dans un conteneur rattaché au réseau Compose (`<projet>_default`) et `SPARK_METRICS_TARGET=<service ou nom du conteneur>:4040`. Prouvé avec un job Spark Structured Streaming réel utilisant `create_spark` (source `rate`, sortie console, requête `vols_scoring`) : avec `SPARK_METRICS_TARGET=vols-net-spark:4040`, la seule cible Spark active de l'API Prometheus était `http://vols-net-spark:4040/metrics/prometheus`, en `up`, avec les séries `inputRate_total_Value` et `processingRate_total_Value`.

Mise en place validée sur la Gold complète (essai de Youssef) :

- le job de scoring est un conteneur de l'image `vols-airflow` nommé `vols-scoring`, sur le réseau Compose ; `SPARK_METRICS_TARGET=vols-scoring:4040` ;
- Kafka est joint par son adresse interne `kafka:29092` (`--bootstrap-server kafka:29092`), pas par `127.0.0.1:9092` ;
- le dossier du run est monté sur `/run` par une surcharge Compose locale, non versionnée : `--data-dir /run`.

**Piège connu : l'entrypoint de l'image est obligatoire sous l'uid 1000.** Lancer le conteneur avec `--entrypoint python` fait planter Spark : l'uid 1000 n'a alors pas d'entrée `passwd` (erreur ivy / `KerberosAuthException`). Garder l'entrypoint de l'image et passer la commande en `bash -c` :

```sh
bash -c 'exec python -B -m src.ml.scoring_streaming --data-dir /run --bootstrap-server kafka:29092'
```

### Autres topologies

- **Job qui publie son port 4040 sur l'hôte Docker Desktop** : cible par défaut `host.docker.internal:4040`, en `up` avec un conteneur Spark qui publie `-p 4040:4040` (essai sur le poste de C, Windows). Ce n'est pas un job lancé directement sur l'hôte : Spark Structured Streaming ne démarre pas sous Windows sans `winutils`.
- **Spark lancé dans WSL : ne fonctionne pas tel que testé chez A.** Avec `SPARK_METRICS_TARGET=<adresse WSL>:4040`, le job `vols_scoring` répond depuis WSL mais Prometheus affiche `down` (`context deadline exceeded`) et Grafana ne montre aucune série Spark. Avec `host.docker.internal:4040`, la connexion est refusée. Ne pas utiliser cette topologie pour la démo ; lancer le scoring dans un conteneur du réseau Compose.

## Limites

- Les noms des séries Spark ont été observés sur un job Structured Streaming réel (Kafka vers console, Spark 3.5.3 dans l'image `vols-airflow`) avec la même configuration `create_spark`. Le job de scoring complet a ensuite tourné sur la Gold complète chez Youssef (voir la section « Essai de recette ») ; ses débits sont faibles et restent à analyser.
- Les alertes émises sont le décalage (offset) du topic `alertes`, pas un compteur applicatif. Le producteur d'alertes est transactionnel : les marqueurs de transaction occupent des offsets (1 message publié, offset final 2 chez A). L'offset est donc un indicateur d'activité, pas un nombre d'alertes.

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Ce qui est déjà validé en local : pile Compose, source et tableau provisionnés, séries Kafka, séries Spark lues sur un vrai job (deux topologies, voir plus haut).

Le rejeu, le scoring et les alertes s'exécutent tous sur la racine du run Airflow de la recette : `data/airflow/runs/<hash>/`, où `<hash>` est les 24 premiers caractères du SHA-256 du `run_id` (affiché par la tâche `preflight` : `Batch run directory: ...`). Cette racine contient le Silver et la Gold du run, et reçoit les tables `gold/connection_scores` et `gold/connection_alerts`. Ne pas utiliser `--data-dir data`.

Depuis la racine du dépôt, avec un broker dont les topics sont vides (projet Compose dédié). Le scoring tourne au premier plan : ouvrir **trois terminaux**, un par commande, dans cet ordre. Dans chacun, définir d'abord les mêmes variables :

```sh
RUN="$PWD/data/airflow/runs/<hash>"
export MLFLOW_TRACKING_URI="<registre de A>"
export COMPOSE_PROJECT_NAME="vols-recette-<identifiant>"
```

Terminal 0 (une fois, avant les trois autres) : le broker et les topics.

```sh
docker compose --profile kafka --profile monitoring up -d --wait
docker compose --profile kafka run --rm kafka-init
```

Terminal 1 : le rejeu (se termine à la fin de la fenêtre).

```sh
python -B -m src.ingestion.kafka_replay_producer --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --start 2024-07-01T12:00:00Z --end 2024-07-01T12:05:00Z --speed 60 --spark-memory 2g
```

Terminal 2 : le scoring, au premier plan (ne rend pas la main ; l'arrêter à la fin du rejeu). Il tourne dans le conteneur `vols-scoring` décrit plus haut (Kafka en `kafka:29092`, run monté sur `/run`, entrypoint de l'image conservé) :

```sh
bash -c 'exec python -B -m src.ml.scoring_streaming --data-dir /run --bootstrap-server kafka:29092'
```

Terminal 3 : les alertes, lancées sans attendre l'arrêt du scoring, une fois la table `$RUN/gold/connection_scores` écrite. Avec `--available-now`, la commande publie les scores déjà présents puis s'arrête seule ; la lancer après que le scoring a écrit les scores du rejeu.

```sh
python -B -m src.alerting.publish_alerts --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --available-now
```

Avec `--available-now`, le scoring traiterait aussi l'existant et s'arrêterait, mais Prometheus ne verrait alors le job que quelques secondes : le laisser au premier plan. Régler `SPARK_METRICS_TARGET` avant de démarrer `prometheus` (voir plus haut).

Résultats attendus :

- Cible Prometheus `spark-streaming` à `up` pendant le job (Status > Targets).
- Séries `..._vols_scoring_inputRate_total_Value` et `..._processingRate_total_Value` non nulles pendant le rejeu.
- Tableau « Vols - flux de démonstration » : débit des topics `vols` et `alertes`, broker à 1, job joignable à 1.
- **Contrôle des alertes** : sur un topic `alertes` initialement vide, le nombre de messages lus en `read_committed` est égal au nombre de lignes de la table Delta `$RUN/gold/connection_alerts`. L'offset du topic (panneau « Offset du topic alertes (activité, pas un nombre d'alertes) ») n'est pas ce nombre : c'est un indicateur d'activité.

```sh
# Messages validés du topic alertes (le consommateur s'arrête après 20 s sans message)
docker compose --profile kafka exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic alertes --from-beginning --consumer-property isolation.level=read_committed --timeout-ms 20000 2>/dev/null | wc -l
```

```sh
# Lignes de la table Delta des alertes
python -B - "$RUN" <<'PY'
from pathlib import Path
import sys

from src.lakehouse.bronze import spark_session

spark = spark_session("2g")
try:
    print(spark.read.format("delta").load(str(Path(sys.argv[1]) / "gold" / "connection_alerts")).count())
finally:
    spark.stop()
PY
```

Déjà validé par Youssef sur la Gold complète : voir la section suivante. Reste à vérifier : le tableau sur un rejeu long et la cause du retard du scoring.

## Essai de recette sur la Gold complète (Youssef, #49 @ 84076e5)

- La chaîne rejeu, scoring, alertes s'exécute sur le run Airflow ; la cible Prometheus `spark-streaming` est `up` ; 1 041 messages lus en `read_committed` sur `alertes` pour 1 041 lignes de la table Delta `gold/connection_alerts`.
- L'offset du topic `alertes` vaut 1 057, soit 1 041 messages et 16 marqueurs de transaction. Le panneau de l'offset s'appelle donc « Offset du topic alertes (activité, pas un nombre d'alertes) » : il ne donne pas le nombre d'alertes, qui reste le contrôle `read_committed` ci-dessus.
- **Le scoring n'a pas tenu le rythme du déclencheur.** Un lot de scoring a pris 375 s pour 98 départs, contre un déclencheur de 10 s : Spark a signalé `Current batch is falling behind`. Les débits du tableau Grafana reflètent ce retard. Cause non analysée ; aucune optimisation n'a été faite dans ce lot.
- **Preuve des séries Spark sur le rejeu complet (Youssef, 13/12 au soir).** `processingRate` non nulle de 22h18 à 22h37, `inputRate` non nulle de 22h25 à 22h37. Les débits d'entrée étaient de 0,22 à 0,27 ligne/s, maximum 0,2687. Les deux séries ne démarrent pas ensemble : 7 min 30 s d'écart entre leurs deux démarrages, **inexpliqué** (non analysé).
- **Limite du streaming actuel, à analyser avant toute mise en production.** Les débits sont faibles (environ 0,25 ligne/s) : les lots durent de 320 à 375 s contre un déclencheur de 10 s. Le tableau montre ce comportement tel quel ; il ne l'explique pas.
- Non mesuré : comportement du tableau sur un rejeu plus long que celui-ci.
