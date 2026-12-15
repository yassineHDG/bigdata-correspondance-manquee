# Catalogue et dictionnaire des données Gold et de service

Complète le [dictionnaire Silver](dictionnaire-silver.md). Ce document décrit les tables produites après Silver : les tables Gold d'un run, les tables de service pour Superset, les topics Kafka et le contrat prévu de l'API de lecture. Il ne duplique pas les 29 features : leurs définitions sont dans l'[interface commune des features](interface-features.md).

Toutes les données sont publiques et anonymisées (BTS, IEM). Aucune colonne ne désigne une personne. Voir la [gouvernance](gouvernance.md).

## Catalogue

| Objet | Emplacement | Format | Produit par | Lu par |
| --- | --- | --- | --- | --- |
| `ml_connection_features` | `<run>/gold/` | Delta, partitions `year`, `month`, `hub` | `src.lakehouse.gold` | entraînement, cube, export Superset |
| `connection_scores` | `<run>/gold/` | Delta | `src.ml.scoring_streaming` | `publish_alerts`, API de lecture |
| `connection_alerts` | `<run>/gold/` | Delta | `src.alerting.publish_alerts` | API de lecture |
| `connection_scores_valid` | `<run>/gold/` | Delta | `src.ml.scoring_batch` | export Superset (`--scores`) |
| `risk_cube` et autres sorties du cube | `<run>/gold/cube/<splits>/` | Parquet | `src.analytics.cube` | export Superset (`--cube`) |
| `silver_alternatives`, `silver_connections`, `silver_flights`, `connection_features` | extrait figé du rejeu, hors Git | Delta ou Parquet | extraction du rejeu du 1er juillet 2024 | API de lecture |
| `config/model_validation_v1.json`, `config/model_importance_v1.json` | dépôt | JSON | export ponctuel de B | API de lecture, panneau Superset de précision et de rappel |
| `daily_hub_risk`, `risk_cube`, `daily_hub_levels`, `model_cost_validation` | base Postgres `serving-db` | tables | `src.analytics.export_serving` | Superset |
| topic `alertes` | Kafka | JSON, 1 partition | `publish_alerts` | démonstration opérateur |
| topic `alertes-publication` | Kafka | registre de publication transactionnel | `publish_alerts` | reprise sans doublon |
| topic `vols` | Kafka | événements de départ rejoués | `kafka_replay_producer` | `scoring_streaming` |

`<run>` est la racine d'un run Airflow, `data/airflow/runs/<hash>/` (voir [monitoring](monitoring.md)). `data/` n'est jamais versionné.

## `connection_scores`

Une ligne par correspondance scorée. Schéma écrit par `src/ml/scoring_streaming.py`.

| Colonne | Type | Sens |
| --- | --- | --- |
| `connection_id` | chaîne | clé de la paire |
| `hub` | chaîne | code IATA du hub |
| `in_crs_dep_ts_utc` | timestamp UTC | instant de décision `T` (départ prévu de l'entrant) |
| `raw_score` | double | sortie brute du classifieur |
| `score` | double | probabilité positive ajustée avec le poids de classe (`with_positive_score`), entre 0 et 1. Seul `score` est affiché |
| `decision` | entier | 1 si `score` ≥ seuil, sinon 0 |
| `model_version`, `run_id` | entier, chaîne | modèle MLflow gelé (version 1, run `2030ee9f…`) |
| `threshold` | double | seuil d'alerte gelé, 0,143, inclusif |

## `connection_alerts`

Une ligne par alerte, publiée aussi sur le topic `alertes`. Schéma `ALERT_SCHEMA` de `src/alerting/publish_alerts.py`.

| Colonne | Type | Sens |
| --- | --- | --- |
| `alert_id` | chaîne | SHA-256 de la clé de l'alerte, identifiant d'idempotence |
| `connection_id`, `hub`, `in_crs_dep_ts_utc` | chaîne, chaîne, timestamp | comme dans les scores |
| `score`, `threshold` | double | score et seuil au moment de l'alerte |
| `run_id`, `model_version` | chaîne, entier | provenance du modèle |
| `decision` | entier | toujours 1 |

Le schéma n'a **pas** d'instant d'émission : le délai entre l'alerte et l'arrivée prévue n'est donc pas mesurable aujourd'hui. Un champ `emitted_at` en UTC, en temps événementiel, est proposé pour un lot ultérieur.

## Tables de service Superset

Seuls des agrégats quittent la Gold pour Postgres. Voir [superset](superset.md).

| Table | Grain | Colonnes |
| --- | --- | --- |
| `daily_hub_risk` | jour UTC de décision, hub, `split` | `pairs`, `labelled_pairs`, `missed_pairs`, `missed_rate` (vide si aucune paire labellisée) |
| `daily_hub_levels` | jour UTC de décision, hub, `split` (toujours `valid`) | `scored_pairs`, `high_pairs`, `medium_pairs`, `low_pairs`, `high_share` ; calculée par `--scores` à partir de `connection_scores_valid` seul, sans Gold ni label |
| `model_cost_validation` | une ligne, validation d'octobre 2024 | `tp`, `fp`, `fn`, `tn`, `threshold`, `run_id` ; chargée par `--cost <fichier JSON de B>`, refusée si le run ou le seuil n'est pas celui de `config/thresholds.yaml` |
| `risk_cube` | colonne `grain` (`all`, hub, routes, compagnie, heure…) | `pairs`, `labelled_pairs`, `missed_pairs`, `missed_rate`, `in_arr_delay_mean`, `in_arr_delay_p90`, `in_late15_rate`, `layover_margin_mean` |

Comptes de `model_cost_validation` (validation d'octobre 2024, run gelé `2030ee9f`, seuil 0,143, jamais le test) : `tp` 187 136, `fp` 435 963, `fn` 201 098, `tn` 7 579 008. Ils redonnent une précision de 30,03 % et un rappel de 48,20 %. Le panneau de coût calcule `fp × 1 + fn × 6`, hypothèse de démonstration posée après coup.

`connection_scores_valid` (octobre 2024 seulement) a les colonnes de `connection_scores` plus `level` (`high`, `medium`, `low`) et `split` ; elle ne contient ni `missed` ni aucun label.

Les mesures sont pondérées par paire, pas par vol entrant distinct. `missed` et `in_arr_delay_min` sont des issues observées : elles décrivent le passé et ne sont jamais des features.

## API de lecture (lot #44, sur `main`)

Documentation des routes : [api/README.md](../api/README.md). L'API est en lecture seule, ne charge pas le modèle et ne re-score rien.

`GET /api/v1/meta` et `GET /api/v1/connections` lisent `connection_scores` (et `connection_features`, `silver_*`, `connection_alerts` si présents). `GET /api/v1/connections/{id}/alternatives` lit `silver_alternatives`. Niveaux de risque : élevé si score ≥ 0,143 ; moyen de 0,07 **inclus** à 0,143 **exclu** (la borne haute du moyen est exclue, pour que 0,143 ne tombe que dans « élevé ») ; faible si score < 0,07. L'API ne sert jamais `missed`, `in_arr_delay_min` ni `raw_score`.

## Lignage

BTS et IEM, Bronze Delta, Silver Delta, Gold `ml_connection_features`, puis `connection_scores` (batch ou rejeu Kafka, même code de features), `connection_alerts` et le topic `alertes`. `connection_scores_valid` (validation d'octobre 2024) alimente `daily_hub_levels`. Les agrégats vont en Postgres pour Superset. Les métriques de Spark et de Kafka vont à Prometheus pour Grafana.
