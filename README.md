# J’ai raté ma correspondance

Cette plateforme aide une équipe opérations à repérer les correspondances à risque, à recevoir des alertes et à examiner des suggestions de vols alternatifs dont la disponibilité reste à vérifier.

## Architecture Lambda

- **Batch** — vols US DOT/BTS et météo METAR → Spark → Delta Lake Bronze, Silver et Gold → analyses Spark SQL et entraînement GBT avec Spark MLlib.
- **Streaming** — rejeu de l’historique dans Kafka → Spark Structured Streaming → scoring et alertes. Les deux chemins partagent les calculs de features et se réconcilient dans Gold.
- **Suivi et restitution** — Airflow, MLflow, Superset, Grafana et une application opérateur React/Vite/TypeScript avec une API de lecture sur Gold.

La démonstration est une **simulation par rejeu** de l’historique. Les passagers de démonstration sont fictifs.

## Données

Le périmètre de départ couvre une année, 3 à 5 compagnies et 10 à 15 hubs. L’année, les compagnies et les hubs seront choisis en phase 1 et versionnés dans `config/perimeter.yaml`. Les données de travail seront stockées localement dans `data/`.

## État de l’installation

Le fichier `docker-compose.yml` définit le projet local `vols`. Spark et Spark MLlib utilisent le CPU.

Pour personnaliser la configuration, copier `.env.example` vers `.env` et y renseigner les variables locales. Le fichier `.env` est ignoré par Git.

[Checklist de démonstration](docs/demo-phase4.md) · [Relevé des essais](docs/essais-phase4.md)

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

Sur la fenêtre figée ci-dessus, attendre **98 départs**. Le topic `vols` reçoit un JSON par départ prévu, ordonné par `crs_dep_ts_utc` puis `flight_id`. Les horaires prévus d’origine sont conservés en UTC et en heure locale. Le message contient aussi le transporteur (`carrier`), les aéroports, `tail_number` et `prev_flight_id`. Les heures et statuts réels, la météo et les historiques restent hors du message. Le temps simulé de départ représente l’instant de décision des correspondances dont ce vol est l’entrant.

### Scoring du rejeu

Avec les tables Delta `silver/flights` et `silver/connections`, Kafka et les dépendances de `requirements-ml.txt` et `requirements-ingestion.txt`, définir `MLFLOW_TRACKING_URI` vers le registre local qui contient `correspondance-manquee-gbt` v1. Si la base SQLite est dans le dossier courant, utiliser la commande ci-dessous. Sinon, indiquer son chemin absolu dans l’URI. Les artefacts du run doivent être accessibles depuis la session Spark.

```sh
export MLFLOW_TRACKING_URI=sqlite:///mlflow.db
python -B -m src.ml.scoring_streaming --data-dir data --bootstrap-server 127.0.0.1:9092
```

Le job lit au plus 100 messages Kafka par micro-batch avec les limites de `config/spark.yaml`. Le watermark est calculé en **temps événementiel UTC**, à partir du départ prévu le plus avancé observé moins cinq minutes. Les événements dépassant le watermark peuvent être écartés par Spark. Le journal expose le watermark, les entrées Kafka et le nombre de lignes écartées pour retard par micro-batch. Le facteur du rejeu change le rythme d’envoi. Les dates d’origine continuent de servir au watermark et aux calculs de disponibilité.

Le job rapproche l’identifiant du vol et son heure prévue des correspondances Silver, puis écrit les scores Delta dans `data/gold/connection_scores`. Chaque ligne indique le seuil et le run du modèle. La version, le seuil gelé de 0,143 et le run de référence sont fixés dans `config/thresholds.yaml`. Les contrôles de disponibilité et les calculs de features utilisent le module partagé avec le batch.

Ajouter `--available-now` pour vider les offsets disponibles puis terminer. Pour un essai isolé, utiliser une instance Kafka dédiée et passer `--checkpoint-dir` et `--output` vers deux nouveaux dossiers sous `data/`. Un nouveau checkpoint démarre aux offsets les plus anciens. Pour cette fenêtre, attendre **5 546 scores Delta**. Les écritures utilisent `txnAppId` (UUID de la requête dans le checkpoint) et `txnVersion` (numéro du micro-batch). La métrique `scores_computed` compte les calculs, y compris lors d’une reprise. Compter les lignes persistées pour confirmer le total.

### Alertes du rejeu

Avec Kafka démarré, les dépendances de `requirements-ingestion.txt` installées et la table `data/gold/connection_scores` disponible :

```sh
python -B -m src.alerting.publish_alerts --data-dir data --bootstrap-server 127.0.0.1:9092
```

Ajouter `--available-now` pour traiter les scores déjà écrits puis terminer. Le job lit un fichier Delta par micro-batch et utilise la mémoire Spark configurée. Les scores ayant une décision d’alerte au seuil gelé ou au-dessus alimentent `data/gold/connection_alerts` et le topic `alertes`. Le message indique l’identifiant d’alerte, la correspondance, le hub, l’instant de décision UTC, le score, le seuil, le run, la version du modèle et la décision. L’alerte signale une correspondance à examiner par l’opérateur. Elle ne déclenche aucune action de rebooking.

L’identifiant est calculé à partir de la correspondance, de l’instant de décision et de la version du modèle. Gold insère uniquement les nouveaux identifiants. Kafka écrit l’alerte et son identifiant de publication dans une même transaction, avec le topic compacté `alertes-publication` créé par le job. Au démarrage, le job reconstruit son index local depuis ce journal. Conserver ce topic pour éviter les doubles publications lors d’un rejeu et lire `alertes` en mode `read_committed`. Une seule instance du producteur d’alertes est active par broker. Sur des sorties et un broker dédiés vides, attendre **1 041 alertes Delta et 1 041 messages Kafka validés**. Les deux sorties peuvent être momentanément décalées si Kafka est indisponible après l’écriture Delta.

### Parité batch et streaming

`config/parity.yaml` fige la fenêtre du **1er juillet 2024, de 12 h 00 inclus à 12 h 05 exclu UTC**, les versions Delta Silver vols et correspondances **v0**, Gold features **v3**, et les empreintes des messages. Ces snapshots n’ont pas de checkpoint Delta. Le test vérifie en ordre les SHA-256 de tous les commits JSON, de la version 0 à la version figée incluse. Le test utilise le seuil météo commun de 90 minutes. Démarrer un projet Compose dédié au test depuis PowerShell :

```powershell
$env:KAFKA_HOST_PORT = '19095'
docker compose -p vols-parity --profile kafka up -d --wait kafka
docker compose -p vols-parity --profile kafka run --rm kafka-init
```

Puis lancer sous WSL avec les dépendances du projet :

```sh
VOLS_PARITY_DATA_DIR="$PWD/data" VOLS_PARITY_KAFKA=127.0.0.1:19095 \
  pytest -v -s tests/test_parity.py
```

Adapter le port à celui du broker dédié. Le test publie les 98 départs figés et capture les features avant le scoring dans le parcours Kafka → Structured Streaming. Il les compare à celles recalculées en batch et à la projection de Gold v3. Le test exige **zéro écart sur les 5 546 lignes et les 31 colonnes**, y compris les clés, les types et les valeurs nulles. Les exports intermédiaires restent dans le répertoire temporaire de pytest.

Les faits historiques dont `available_at_utc` est à T ou après T sont exclus par les deux chemins. Un METAR à T ou après T est également exclu, et un rapport antérieur de plus de 90 minutes ne nourrit pas les variables météo. Le job lit ces faits dans Silver. Le watermark s’applique aux départs du topic `vols` et un départ écarté peut expliquer une clé absente. Un agrégat rétrospectif peut changer si un fait absent du snapshot en ligne était disponible avant T et est ajouté au snapshot de référence. Cet écart se diagnostique sur des entrées différentes. Le test sur entrées identiques exige toujours zéro différence.

### Reprise du rejeu

Pour reprendre un consommateur, relancer la même commande avec le **même checkpoint et la même table de sortie**. Le scoring utilise l’identité de la requête Spark conservée dans le checkpoint et le numéro de micro-batch comme identifiant de transaction Delta. Si le processeur s’arrête après l’écriture Delta et avant la validation du micro-batch par Spark, Delta ignore la seconde écriture du même lot. Un checkpoint neuf représente une nouvelle exécution. Utiliser alors une nouvelle table de scores.

Le job d’alertes écrit d’abord dans Gold. Si Kafka tombe à cet instant, les alertes sont présentes dans Delta et restent à publier. Après remise en service du broker, la reprise avec le même checkpoint publie les alertes manquantes. Si le job s’arrête après le commit Kafka et avant la validation du micro-batch, le journal compacté `alertes-publication` permet de retrouver les identifiants déjà publiés et d’écarter leur réémission. Les lecteurs utilisent `read_committed`. Conserver le volume Kafka et ce journal.

Le test d’intégration utilise deux projets Compose jetables successifs (ports 19096 et 19097) et les 98 départs de la fenêtre figée du lot 5. Il coupe les consommateurs dans les micro-batchs avant leur validation Spark, arrête réellement le broker entre Delta et Kafka, puis compare les tables Delta et les messages Kafka du run repris avec ceux du témoin. Depuis la racine sous WSL, avec le registre du modèle v1 et Docker Desktop accessibles :

```sh
VOLS_RECOVERY_DATA_DIR="$PWD/data" MLFLOW_TRACKING_URI=sqlite:///mlflow.db \
  pytest -v -s tests/test_streaming_recovery.py
```

Adapter `VOLS_RECOVERY_DATA_DIR` et `MLFLOW_TRACKING_URI` à la copie Silver et au registre locaux. Le témoin et la reprise doivent chacun produire **98 départs, 5 546 scores, 1 041 alertes Delta et 1 041 messages Kafka** avec **zéro perte, zéro doublon et zéro écart**. Attendre 116 alertes récupérées après la panne et zéro nouvelle publication lors du rejeu du micro-batch 0. Le test conserve ses journaux et checkpoints dans le répertoire temporaire de pytest.

## DAG Airflow

`vols_batch` est déclenché manuellement. Airflow 3.4.0 tourne en CPU avec `LocalExecutor`,
une seule tâche à la fois et PostgreSQL 16.14. Le profil `airflow` démarre la base, applique
les migrations, puis lance l’API, le scheduler et le processeur de DAG. L’interface est
accessible sur `127.0.0.1`. Le compte administrateur local est `admin` par défaut.

Copier `.env.example` vers `.env` si nécessaire et renseigner `AIRFLOW_DB_PASSWORD` et
`AIRFLOW_JWT_SECRET` avec deux valeurs hexadécimales différentes générées avec
`openssl rand -hex 32`. Sur Linux, régler `AIRFLOW_UID` sur son UID et vérifier que
le répertoire `data/` est accessible en écriture par cet UID. Sous Docker Desktop,
garder la valeur par défaut si le montage est accessible.

Prérequis découvert pendant la recette : quand `data/` est sur un disque Windows monté,
`AIRFLOW_UID=1000` est obligatoire. Sans cela, la tâche `bronze` échoue avec
`chmod ... Operation not permitted`.

```bash
docker compose --profile airflow config --quiet
docker compose --profile airflow build airflow-init
docker compose --profile airflow up -d --wait
docker compose --profile airflow exec -T airflow-api-server cat /opt/airflow/runtime/passwords.json
docker compose --profile airflow exec -T airflow-dag-processor airflow dags list
```

Ouvrir `http://127.0.0.1:8080` (port réglable avec `AIRFLOW_WEB_PORT`) et se connecter
avec l’utilisateur `AIRFLOW_ADMIN_USER` et le mot de passe généré dans le volume
`airflow-runtime`. Garder ce fichier et `.env` en local.

### Essai sur l’échantillon Gold

Placer l’échantillon transmis hors Git sous `data/sample-gold/`. Dans l’interface,
déclencher `vols_batch` avec `mode=sample` (valeur par défaut) et
`validate_parity=false`. Seule la branche `sample_gold` s’exécute après la sélection
du mode. Elle relit le Parquet en Spark local (un thread, 1 Gio), vérifie le schéma
Gold v1 et les totaux (ATL, novembre 2024, split test, 5 000 paires labellisées,
162 ratées), puis exécute la requête Spark SQL de risque. Le journal de tâche
indique les comptes et `"cube": "ok"`. Ce mode ne requiert ni Kafka ni MLflow.

Test du graphe et des garde-fous avec l’interpréteur Airflow du conteneur.

```bash
docker compose --profile airflow exec -T airflow-dag-processor env PYTHONPATH=/opt/vols:/home/airflow/.airflow-test python -m pytest -p no:cacheprovider tests/test_airflow_dag.py
```

### Exécution complète sur la machine de A

Rendre accessibles `data/bts/` (les 12 ZIP de 2024), `data/metar/` et le registre
MLflow avec ses artefacts. La valeur de suivi par défaut est
`sqlite:////opt/vols/data/mlflow.db`. Pour un serveur MLflow déjà accessible par le
réseau du conteneur, renseigner son URL dans `MLFLOW_TRACKING_URI` et vérifier que les
artefacts du modèle v1 sont eux aussi accessibles depuis le conteneur.

Si le registre est dans WSL avec SQLite et des URI d’artefacts `file:`, lancer Compose
depuis la distribution WSL qui détient ces fichiers. Relever les chemins absolus de
la base et des artefacts du modèle v1 dans MLflow. Garder les mêmes chemins côté
conteneur, car les URI enregistrées désignent ces emplacements. Créer localement
`.docker/compose.airflow-mlflow.yml`, ignoré par Git.

```yaml
services:
  airflow-scheduler:
    volumes:
      - "${VOLS_MLFLOW_DB_DIR:?définir le dossier SQLite WSL}:${VOLS_MLFLOW_DB_DIR}"
      - "${VOLS_MLFLOW_ARTIFACT_DIR:?définir le dossier des artefacts WSL}:${VOLS_MLFLOW_ARTIFACT_DIR}"
```

Ces variables désignent les répertoires absolus dans WSL. Le premier contient la
base SQLite et ses fichiers auxiliaires. Le second couvre les artefacts locaux
du modèle v1 et l’emplacement d’écriture des nouveaux runs. Ajouter un montage
pour chaque emplacement distinct si nécessaire. Un seul montage suffit quand un
même répertoire couvre les deux. Le scheduler exécute les tâches avec
`LocalExecutor`. Son UID doit pouvoir lire le modèle v1 et écrire dans le répertoire
SQLite et dans celui des nouveaux artefacts.

```bash
export VOLS_MLFLOW_DB_DIR=/chemin/absolu/du/registre
export VOLS_MLFLOW_ARTIFACT_DIR=/chemin/absolu/des/artefacts
export MLFLOW_TRACKING_URI="sqlite:///${VOLS_MLFLOW_DB_DIR}/mlflow.db"
compose=(docker compose -f docker-compose.yml -f .docker/compose.airflow-mlflow.yml --profile airflow)
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait
"${compose[@]}" exec -T airflow-scheduler /opt/vols-venv/bin/python \
  -m src.orchestration.pipeline tracking /opt/vols/data
```

Adapter le nom `mlflow.db` si besoin. Le précontrôle vérifie le modèle v1,
le run `2030ee9f…`, son seuil gelé à `0,143` et l’accès à son artefact `MLmodel`
avant de lancer les jobs Spark complets.

Déclencher `vols_batch` avec `mode=full`. Les tâches enchaînent précontrôle → Bronze
→ Silver → vérification Great Expectations → Gold → contrôle Gold → cube Spark SQL
(split train) → entraînement GBT → vérification MLflow. Les sorties sont isolées
dans `data/airflow/runs/`. Le chemin exact figure dans le journal du précontrôle.
Chaque nouveau run dispose d’un chemin neuf. Après un échec, inspecter les sorties
avant de relancer une tâche, car certains jobs refusent un chemin déjà créé.

L’entraînement utilise 100 % du split train, la graine 42 et `--skip-test-eval`.
Il choisit son seuil sur validation et consigne les métriques de validation dans
`correspondance-manquee`, avec le commit Git, la version Delta, le périmètre,
les effectifs, les features et les paramètres. `model_ready` exige un run terminé
avec `test_evaluated=false` et les métriques de validation. Aucun modèle n’est
promu et le seuil de référence reste gelé.

`VOLS_TRAIN_MEMORY` règle le tas JVM du driver Spark pour l’entraînement
(`4g` par défaut, mode local `local[2]`). Prévoir de la marge dans la mémoire
allouée à Docker/WSL pour les autres allocations de Spark et pour Python, Airflow
et PostgreSQL. Pour ajuster le tas après mesure sur la machine de A, modifier
`.env`, puis appliquer la configuration avec `"${compose[@]}" up -d --wait`.
Vérifier la mémoire Docker avec `docker info --format '{{.MemTotal}}'` (octets)
et la valeur passée au scheduler avec
`"${compose[@]}" exec -T airflow-scheduler printenv VOLS_TRAIN_MEMORY`.
Les autres jobs batch conservent `2g`. Relever les sorties et la durée de la
chaîne sur la machine de A pour la recette et la co-signature A+C.

Les jobs de simulation par rejeu Kafka restent déclenchés manuellement avec les
commandes des sections [Rejouer les départs historiques](#rejouer-les-départs-historiques),
[Scoring du rejeu](#scoring-du-rejeu) et [Alertes du rejeu](#alertes-du-rejeu). Leur
cycle de vie et leurs checkpoints sont indépendants du run batch. En mode complet,
`validate_parity=true` ajoute le test de parité figé à la fin. Il exige
`VOLS_PARITY_DATA_DIR` (chemin conteneur des snapshots) et `VOLS_PARITY_KAFKA`
(adresse conteneur d’un broker de test dédié et vide), comme dans
[Parité batch et streaming](#parité-batch-et-streaming).

Arrêt du profil en conservant la base, les logs et les données locales.

```bash
docker compose --profile airflow stop airflow-dag-processor airflow-scheduler airflow-api-server airflow-db
```

## Application opérateur

Application React en lecture seule (liste des correspondances en danger, détail, aéroports) servie par une API FastAPI qui lit des tables Gold ou l'extrait de rejeu. Elle ne charge ni le modèle ni Spark, ne re-score rien et n'écrit rien. Elle recommande, l'opérateur décide : aucune réservation n'est faite.

Sans Docker, pour développer : voir [api/README.md](api/README.md) et [frontend/README.md](frontend/README.md).

Avec Docker (profil `app`, publié uniquement sur 127.0.0.1) :

```sh
VOLS_API_DATA_DIR=<dossier des tables> docker compose --profile app up -d --build --wait
```

L'application répond sur <http://127.0.0.1:8081> (`APP_HOST_PORT`), l'API sur `http://127.0.0.1:8000` (`API_HOST_PORT`). `VOLS_API_DATA_DIR` désigne un dossier contenant `connection_scores` et, facultativement, `connection_features`, `connection_alerts`, `silver_connections`, `silver_flights`, `silver_alternatives`, en Delta ou Parquet. Il est monté en lecture seule. Aucune donnée n'est copiée dans l'image ni dans Git. Le serveur web ne laisse passer que GET et HEAD vers l'API.

Pour arrêter : `docker compose --profile app down`.

Les chiffres d'importance globale du modèle viennent de `config/model_importance_v1.json`, export ponctuel communiqué par A et B, non recalculé ici.

## Équipe et GitHub

- A, Codex — infrastructure locale, ingestion, lakehouse et qualité des données.
- B, Claude Code — analytics et machine learning.
- C, Codex — orchestration, restitution, gouvernance et administration GitHub.

Chaque tâche est liée à une issue et traitée sur une branche `feat/…` avec des Conventional Commits en anglais. La fusion dans `main` se fait par PR approuvée et squash. A relit B, B relit C et C relit A.

Voir le [cahier des charges](CAHIER_DES_CHARGES.pdf), son [extraction Markdown](CAHIER_DES_CHARGES.md) et le [suivi de conformité](docs/conformite-cdc.md).
