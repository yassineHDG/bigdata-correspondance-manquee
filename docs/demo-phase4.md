# Démonstration de la phase 4

Sur main après fusion, présenter une **simulation par rejeu** de départs historiques du 1er juillet 2024, de 12 h 00 incluse à 12 h 05 exclue UTC.

Pour la démonstration complète (Superset et application opérateur comprises), voir [demo-46.md](demo-46.md).

## Prérequis

Depuis la racine sous WSL, utiliser Java, Docker Compose v2 et les snapshots Silver vols/correspondances v0 et Gold features v3 de A (ou une copie vérifiée selon [le manifeste](../config/parity.yaml)). Le producteur, le scoring et la reprise ont besoin de Silver. La parité exige aussi Gold v3. Pour le scoring et la reprise, utiliser le registre de A avec le pipeline MLflow v1, le run 2030ee9f0c6c4d3d947d617a0e256c92 et le seuil gelé 0,143. Les artefacts du modèle doivent être accessibles. Les alertes exigent la table de scores produite pendant la démo.

```sh
python -m pip install -r requirements-ingestion.txt -r requirements-ml.txt
export MLFLOW_TRACKING_URI="sqlite:///$PWD/mlflow.db"
RUN="$(mktemp -d "$PWD/data/demo-phase4.XXXXXXXX")"
ln -s "$PWD/data/silver" "$RUN/silver"
export COMPOSE_PROJECT_NAME="vols-demo-$(date +%s)" KAFKA_HOST_PORT=19094
docker compose --profile kafka config --quiet
docker compose --profile kafka up -d --wait kafka
docker compose --profile kafka run --rm kafka-init
python -B scripts/check_kafka.py
```

Adapter l’URI au registre réel. Le répertoire de sortie et le broker sont dédiés à cet essai.

## Rejeu, scoring et alerte

```sh
python -B -m src.ingestion.kafka_replay_producer --data-dir "$RUN" --bootstrap-server 127.0.0.1:19094 --start 2024-07-01T12:00:00Z --end 2024-07-01T12:05:00Z --speed 60 --spark-memory 2g
python -B -m src.ml.scoring_streaming --data-dir "$RUN" --bootstrap-server 127.0.0.1:19094 --available-now
python -B -m src.alerting.publish_alerts --data-dir "$RUN" --bootstrap-server 127.0.0.1:19094 --available-now
docker compose --profile kafka exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic alertes --from-beginning --consumer-property isolation.level=read_committed --max-messages 1 --timeout-ms 10000
```

- [ ] Observer 98 départs dans le journal du producteur.
- [ ] Relire 5 546 lignes dans $RUN/gold/connection_scores et 1 041 dans $RUN/gold/connection_alerts. Le journal scores_computed peut recompter des scores en cas de reprise.
- [ ] Attendre 1 041 publications Kafka validées sur le broker vide, d’après le total alerts_published. Le test de reprise vérifie aussi directement les messages Kafka. Montrer un message validé comme proposition à l’opérateur. Voir les [critères d’interface](conformite-cdc.md#vérifications-opérateur).

```sh
python -B - "$RUN" <<'PY'
from pathlib import Path
import sys

from src.lakehouse.bronze import spark_session

spark = spark_session("2g")
try:
    for table, expected in [("connection_scores", 5546), ("connection_alerts", 1041)]:
        count = spark.read.format("delta").load(str(Path(sys.argv[1]) / "gold" / table)).count()
        print(f"{table}: {count}")
        assert count == expected, (table, count, expected)
finally:
    spark.stop()
PY
```

## Parité et reprise

La parité utilise un autre broker vide sur le port 19095. Le test de reprise crée ses deux projets Compose sur les ports 19096 et 19097.

```sh
PARITY_PROJECT="$COMPOSE_PROJECT_NAME-parity"
KAFKA_HOST_PORT=19095 docker compose -p "$PARITY_PROJECT" --profile kafka up -d --wait kafka
KAFKA_HOST_PORT=19095 docker compose -p "$PARITY_PROJECT" --profile kafka run --rm kafka-init
VOLS_PARITY_DATA_DIR="$PWD/data" VOLS_PARITY_KAFKA=127.0.0.1:19095 pytest -v -s tests/test_parity.py::test_frozen_silver_kafka_and_gold_feature_parity
KAFKA_HOST_PORT=19095 docker compose -p "$PARITY_PROJECT" --profile kafka down
VOLS_RECOVERY_DATA_DIR="$PWD/data" pytest -v -s tests/test_streaming_recovery.py::test_checkpoint_recovery_matches_uninterrupted_run
docker compose --profile kafka down
```

- [ ] Parité entre batch, streaming et Gold v3. Attendre zéro écart sur 5 546 lignes et 31 colonnes, clés, types, valeurs et valeurs nulles compris.
- [ ] Reprise et témoin. Attendre 98 départs, 5 546 scores, 1 041 alertes Delta et 1 041 messages Kafka dans chaque exécution, avec zéro perte, zéro doublon et zéro écart. Après la panne, vérifier zéro message validé avant reprise, 116 alertes récupérées, puis zéro nouvelle publication au rejeu du micro-batch 0.
- [ ] Noter le SHA de main, les temps et les résultats observés dans [le relevé des essais](essais-phase4.md). Un test ignoré laisse le contrôle à effectuer sur la machine équipée.
