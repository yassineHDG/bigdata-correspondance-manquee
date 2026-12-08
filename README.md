# J’ai raté ma correspondance

Cette plateforme aide une équipe opérations à repérer les correspondances à risque, à recevoir des alertes et à examiner des suggestions de vols alternatifs dont la disponibilité reste à vérifier.

## Architecture Lambda

- **Batch** — vols US DOT/BTS et météo METAR → Spark → Delta Lake Bronze, Silver et Gold → analyses Spark SQL et entraînement GBT avec Spark MLlib.
- **Streaming** — rejeu de l’historique dans Kafka → Spark Structured Streaming → scoring et alertes. Les deux chemins partagent les calculs de features et se réconcilient dans Gold.
- **Suivi et restitution** — Airflow, MLflow, Superset, Grafana et une application opérateur React/Vite/TypeScript avec une API de lecture sur Gold.

Le temps réel de la démonstration est simulé par rejeu de l’historique. Les passagers de démonstration sont fictifs.

## Données

Le périmètre de départ couvre une année, 3 à 5 compagnies et 10 à 15 hubs. L’année, les compagnies et les hubs seront choisis en phase 1 et versionnés dans `config/perimeter.yaml`. Les données de travail seront stockées localement dans `data/`.

## État de l’installation

Le fichier `docker-compose.yml` définit le projet local `vols`. Spark et Spark MLlib utilisent le CPU.

Pour personnaliser la configuration, copier `.env.example` vers `.env` et y renseigner les variables locales. Le fichier `.env` est ignoré par Git.

### Kafka local

Depuis la racine du dépôt, avec Docker Compose v2 et Python 3 disponibles, démarrer le broker puis initialiser les topics et lancer le test de fumée.

```sh
docker compose --profile kafka config --quiet
docker compose --profile kafka up -d --wait kafka
docker compose --profile kafka run --rm kafka-init
python -B scripts/check_kafka.py
```

Ce profil lance un broker Kafka KRaft local. `vols` et `alertes` ont chacun une partition et un réplica. Depuis la machine hôte, utiliser `127.0.0.1:9092` (port configurable via `KAFKA_HOST_PORT`). Depuis le réseau Compose, utiliser `kafka:29092`. Le test vérifie les deux topics et compare le message produit au message consommé sur un topic temporaire qu’il supprime ensuite.

Pour arrêter le profil en conservant les messages, exécuter `docker compose --profile kafka down`. Le volume `kafka-data` conserve les données entre deux démarrages. Cette infrastructure sert à la **simulation par rejeu** de l’historique.

### Rejouer les départs historiques

Avec Java, le profil Kafka démarré et Silver déjà produit, installer les dépendances avec `python -m pip install -r requirements-ingestion.txt`. Depuis la racine du dépôt, cet exemple rejoue cinq minutes de départs prévus à 60×.

```sh
python -B -m src.ingestion.kafka_replay_producer --data-dir data --start 2024-07-01T12:00:00Z --end 2024-07-01T12:05:00Z --speed 60 --spark-memory 2g
```

- `--start` est inclus et `--end` exclu, en UTC. Pour la vitesse réelle, utiliser `--speed 1` ou omettre l’option.
- `--data-dir` désigne le dossier contenant la table Delta `silver/flights`. Spark filtre la fenêtre et transmet les partitions triées une par une. Commencer par une fenêtre courte.
- `--bootstrap-server` vaut `127.0.0.1:9092` par défaut. Si le port Compose a été changé, indiquer l’adresse correspondante.

Le topic `vols` reçoit un JSON par départ prévu, ordonné par `crs_dep_ts_utc` puis `flight_id`. Les horaires prévus d’origine sont conservés en UTC et en heure locale. Le message contient aussi le transporteur (`carrier`), les aéroports, `tail_number` et `prev_flight_id`. Les heures et statuts réels, la météo et les historiques restent hors du message. Le temps simulé de départ représente l’instant de décision des correspondances dont ce vol est l’entrant.

## Équipe et GitHub

- A, Codex — infrastructure locale, ingestion, lakehouse et qualité des données.
- B, Claude Code — analytics et machine learning.
- C, Codex — orchestration, restitution, gouvernance et administration GitHub.

Chaque tâche est liée à une issue et traitée sur une branche `feat/…` avec des Conventional Commits en anglais. La fusion dans `main` se fait par PR approuvée et squash. A relit B, B relit C et C relit A.

Voir le [cahier des charges](CAHIER_DES_CHARGES.pdf), son [extraction Markdown](CAHIER_DES_CHARGES.md) et le [suivi de conformité](docs/conformite-cdc.md).
