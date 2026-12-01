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

Le fichier `docker-compose.yml` définit le projet local `vols`. Vérifier le squelette Compose à la racine du dépôt avec `docker compose --env-file .env.example config --quiet`.

Pour personnaliser la configuration, copier `.env.example` vers `.env` et y renseigner les variables locales. Le fichier `.env` est ignoré par Git.

Les services, leurs profils et les instructions de lancement seront ajoutés au fil des phases. Spark et Spark MLlib utilisent le CPU.

## Équipe et GitHub

- A, Codex — infrastructure locale, ingestion, lakehouse et qualité des données.
- B, Claude Code — analytics et machine learning.
- C, Codex — orchestration, restitution, gouvernance et administration GitHub.

Chaque tâche est liée à une issue et traitée sur une branche `feat/…` avec des Conventional Commits en anglais. La fusion dans `main` se fait par PR approuvée et squash. A relit B, B relit C et C relit A.

Voir le [cahier des charges](CAHIER_DES_CHARGES.pdf), son [extraction Markdown](CAHIER_DES_CHARGES.md) et le [suivi de conformité](docs/conformite-cdc.md).