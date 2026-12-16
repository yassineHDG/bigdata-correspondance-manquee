# Script de démonstration chronométrée (#46)

Ordre de présentation : démarrage Compose, rejeu, scoring et alertes, Grafana, Superset, application opérateur. Pour chaque étape : la commande exacte, le résultat attendu, la phrase à dire au jury et la limite honnête à assumer.

Ce script complète la [checklist de la phase 4](demo-phase4.md), le [monitoring](monitoring.md), le [tableau de bord Superset](superset.md) et le [README](../README.md#application-opérateur). Les chiffres attendus viennent de ces documents ; si un chiffre observé diffère, le noter tel quel, ne pas l'ajuster.

## Ce que la démonstration est, et n'est pas

- C'est une **simulation par rejeu** : des départs historiques du 1er juillet 2024, de 12 h 00 incluse à 12 h 05 exclue UTC, rejoués à 60× dans Kafka. Ce n'est pas un flux réel.
- Le système **recommande, il n'exécute pas** : aucune réservation, aucun passager représenté. Les alternatives ont une **disponibilité non vérifiée**.
- Les chiffres de précision, de rappel, de coût et de part prédite viennent de la **validation d'octobre 2024**, jamais du jeu de test.

## Avant le chrono (préparation, à ne pas chronométrer)

Depuis la racine du dépôt, sous WSL (Java, Docker Compose v2), avec le run Airflow de la recette et le registre MLflow de A (modèle v1, run `2030ee9f0c6c4d3d947d617a0e256c92`, seuil 0,143). Détails : [demo-phase4.md](demo-phase4.md#prérequis) et [monitoring.md](monitoring.md#revalidation-sur-la-gold-complète-à-lancer-là-où-elle-se-trouve).

```sh
export RUN="$PWD/data/airflow/runs/<hash>"
export MLFLOW_TRACKING_URI="<registre de A>"
export COMPOSE_PROJECT_NAME="vols-demo46"
git rev-parse --short HEAD
```

Noter le SHA affiché : c'est celui de `main` pour la répétition.

**Données de Superset**, chargées avant la démonstration (l'export de `daily_hub_risk` sur la Gold complète a pris 22 min 32 s chez Youssef) :

```sh
docker compose --profile superset up -d --build --wait
cat > "$RUN/cost_validation.json" <<'EOF'
{"tp": 187136, "fp": 435963, "fn": 201098, "tn": 7579008, "threshold": 0.143, "run_id": "2030ee9f0c6c4d3d947d617a0e256c92"}
EOF
python -m src.analytics.export_serving --gold "$RUN/gold/ml_connection_features" --spark-memory 4g
python -m src.analytics.export_serving --scores "$RUN/gold/connection_scores_valid" --cost "$RUN/cost_validation.json"
python "$PWD/docker/superset/provision.py"
docker compose --profile superset restart superset
```

`--gold` peut être remplacé par `data/sample-gold/ml_connection_features` pour un essai rapide : les taux affichés sont alors ceux de l'échantillon de 5 000 lignes, pas ceux de la Gold. Le redémarrage de `superset` applique le format français des nombres (`superset_config.py`). Les comptes `tp`, `fp`, `fn`, `tn` sont ceux de la validation d'octobre 2024 communiqués par A et B ; l'export refuse un fichier d'un autre run ou d'un autre seuil.

**Données de l'application opérateur.** Dossier d'extrait figé du rejeu (`connection_scores`, `connection_alerts`, `connection_features`, `silver_connections`, `silver_flights`, `silver_alternatives`, environ 750 Ko), fourni par C hors de Git. Sans lui, l'application affiche les scores mais ni les vols ni les alternatives.

Le zip de l'extrait (`vols-extrait-rejeu-2024-07-01.zip`, environ 750 Ko, fourni hors de Git) contient des fichiers `.parquet` à plat, pas des dossiers. L'API lit un dossier par table : il faut ranger chaque fichier dans un dossier de ce nom, et `gold_features.parquet` devient `connection_features`. `silver_replayed_departures.parquet` et `README.md` sont ignorés par l'API.

```sh
unzip <zip de l'extrait> -d "$PWD/data/extrait"
mkdir -p "$PWD/data/api"
for t in connection_scores connection_alerts silver_alternatives silver_connections silver_flights; do
  mkdir -p "$PWD/data/api/$t" && cp "$PWD/data/extrait/$t.parquet" "$PWD/data/api/$t/part-0.parquet"
done
mkdir -p "$PWD/data/api/connection_features"
cp "$PWD/data/extrait/gold_features.parquet" "$PWD/data/api/connection_features/part-0.parquet"
ls "$PWD/data/api"
export VOLS_API_DATA_DIR="$PWD/data/api"
```

`ls` doit lister exactement `connection_alerts`, `connection_features`, `connection_scores`, `silver_alternatives`, `silver_connections` et `silver_flights`. Si un dossier manque ou garde un autre nom, l'API répond `connection_scores not found` ou l'application n'affiche que les scores. `data/` n'est jamais versionné.

## Étape 1 · Démarrage Compose

Commande :

```sh
docker compose --profile kafka --profile monitoring --profile app up -d --build --wait
docker compose --profile kafka run --rm kafka-init
python -B scripts/check_kafka.py
```

Résultat attendu :

- Kafka, l'exportateur Kafka, Prometheus et Grafana démarrent ; `api` en bonne santé, `web` démarré ; `check_kafka.py` réussit.
- Grafana : http://127.0.0.1:3000 (`admin`, mot de passe `GRAFANA_ADMIN_PASSWORD`, `admin` par défaut en local). Application : http://127.0.0.1:8081. API : http://127.0.0.1:8000/api/docs.
- Le profil `monitoring` seul échoue : il exige `kafka`.

À dire : « Tout tourne sur un poste, services publiés sur 127.0.0.1 seulement : Kafka, Spark, Grafana, Superset et l'application. »

Limite à assumer : les mots de passe `admin` et la clé Superset sont des **valeurs locales de démonstration**, voir la [gouvernance](gouvernance.md#sécurité-de-base).

## Étape 2 · Rejeu

Commande :

```sh
python -B -m src.ingestion.kafka_replay_producer --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --start 2024-07-01T12:00:00Z --end 2024-07-01T12:05:00Z --speed 60 --spark-memory 2g
```

Résultat attendu : **98 départs** dans le journal du producteur, sur le topic `vols` (compter environ 47 s mesurées à la répétition de B ; A avait relevé 20 s sur sa machine).

À dire : « Nous rejouons cinq minutes de départs réels du 1er juillet 2024, accélérées 60 fois. Le modèle ne voit que ce qui est connu à l'instant de décision. »

Limite à assumer : **c'est une simulation par rejeu**, pas un flux réel. Les événements au-delà du watermark de 5 minutes sont écartés.

## Étape 3 · Scoring et alertes

Commande :

```sh
python -B -m src.ml.scoring_streaming --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --available-now
python -B -m src.alerting.publish_alerts --data-dir "$RUN" --bootstrap-server 127.0.0.1:9092 --available-now
docker compose --profile kafka exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic alertes --from-beginning --consumer-property isolation.level=read_committed --max-messages 1 --timeout-ms 10000
```

Résultat attendu :

- **5 546 scores** dans `$RUN/gold/connection_scores` et **1 041 alertes** dans `$RUN/gold/connection_alerts` ;
- **1 041 messages** validés (`read_committed`) sur `alertes`, un message affiché comme proposition à l'opérateur ;
- pour compter : le script de la [checklist](demo-phase4.md#rejeu-scoring-et-alerte) (`connection_scores: 5546`, `connection_alerts: 1041`).

À dire : « Chaque correspondance reçoit une probabilité estimée. Au-dessus du seuil gelé de 0,143, une alerte est publiée une seule fois, même après une reprise. »

Limite à assumer : le scoring continu sur la Gold complète est **lent** (de l'ordre de 0,25 ligne par seconde, lots de 320 à 375 s contre un déclencheur de 10 s, essai de Youssef), non analysé. La démonstration utilise `--available-now` pour cette raison. Avec ce mode, le panneau « Job Spark joignable » de Grafana affiche 0, ce qui est normal ; le job suivi en direct tourne dans un conteneur du réseau Compose ([monitoring.md](monitoring.md#chemin-de-démo-supporté--spark-dans-un-conteneur-du-réseau-compose)).

## Étape 4 · Grafana

Ouvrir http://127.0.0.1:3000, tableau « Vols - flux de démonstration ».

Résultat attendu :

- broker Kafka à 1 ; messages des topics `vols` (98) et `alertes` ; débit par topic ;
- l'offset du topic `alertes` est un indicateur d'activité, **pas** le nombre d'alertes (les marqueurs de transaction occupent des offsets) : le nombre d'alertes est le contrôle `read_committed` de l'étape 3.

À dire : « Grafana montre la santé du flux, pas la qualité du modèle. Le nombre d'alertes se vérifie dans les messages validés. »

Limite à assumer : le comportement du tableau sur un rejeu plus long n'est pas mesuré, et le retard du scoring n'est pas expliqué.

## Étape 5 · Superset

Ouvrir http://127.0.0.1:8088 (`admin`, `SUPERSET_ADMIN_PASSWORD`, `admin` par défaut en local), tableau « Vols - dashboard métier ».

Résultat attendu, dans l'ordre :

1. **Taux de correspondances ratées**, par jour et par aéroport, et total (taux observé de la Gold, exclut les paires sans label).
2. **Part prédite en risque élevé par hub**, mention « octobre 2024 uniquement (validation), test non scoré ». Niveaux sur la validation : élevé 7,90 % des correspondances (30,0 % observées en ratées), moyen 7,85 % (9,2 %), faible 84,25 % (2,0 %).
3. **Précision 30,03 %, rappel 48,20 %** au seuil 0,143, run gelé 2030ee9f, « Jamais le test ».
4. **Coût relatif 1 642 551**, soit 435 963 × 1 + 201 098 × 6 (faux positifs × 1, faux négatifs × 6), présenté comme hypothèse post-hoc.
5. **Délai alerte vers arrivée : non mesurable aujourd'hui**, sans chiffre. Et le bloc **alternatives** qui renvoie à l'application opérateur.

À dire : « Le modèle repère 48,20 % des correspondances manquées, et 30,03 % de ses alertes sont justes. Le coût est une hypothèse d'illustration : une correspondance manquée vaut six fausses alertes. Elle ne justifie pas le seuil, choisi par contrainte. Le délai entre l'alerte et l'arrivée, nous ne pouvons pas le mesurer : le schéma des alertes n'a pas d'instant d'émission, nous proposons `emitted_at` en UTC. »

Limites à assumer : validation d'octobre 2024 seulement, test non scoré ; « faible » ne veut pas dire « sûr » (36 % des correspondances ratées tombent en faible) ; le coût n'est pas un coût en euros ; le taux observé et le risque prédit sont deux panneaux séparés, jamais combinés.

## Étape 6 · Application opérateur

Ouvrir http://127.0.0.1:8081. Le bandeau « Démonstration - flux rejoué à partir de données historiques, passagers fictifs » est permanent.

Parcours :

1. **Liste** : correspondances triées par score décroissant, filtres par aéroport et par niveau, rejeu (« Revoir le rejeu »). Sur l'extrait : 5 546 correspondances évaluées sur 12 aéroports, **1 041 en risque élevé**, 801 moyen, 3 704 faible.
2. **Détail** d'une correspondance en risque élevé : niveau (libellé, icône et couleur), probabilité estimée, facteurs, vols entrant et sortant, importance globale du modèle. Bouton « Proposer à l'opérateur » : il marque une proposition dans le navigateur, sans réservation.
3. **Alternatives** : vols postérieurs sur la même route, triés par heure de départ, marqués « disponibilité non vérifiée ». Une correspondance entre compagnies différentes est signalée « non protégée » si les billets sont séparés.
4. **Aéroports** : décompte par niveau et part estimée en risque élevé.

À dire : « L'opérateur voit les correspondances en danger, comprend pourquoi, et choisit. Le système propose, il ne réserve rien. Nous ne savons pas s'il reste des places : les sources n'ont pas ces données. »

Limites à assumer : extrait figé du rejeu du 1er juillet 2024 ; les alternatives vont du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC et leur **disponibilité n'est pas vérifiée** ; aucun passager n'est représenté ; « risque faible » ne signifie pas « sûr » ; les chiffres d'importance globale viennent de `config/model_importance_v1.json` et n'expliquent pas une prédiction.

## Limites connues du script

- Les couleurs du tableau Grafana n'ont pas été retouchées : certains panneaux gardent les couleurs par défaut, sans lien avec le niveau de risque.
- `docker compose up --build` reconstruit les images : la première exécution est nettement plus longue que les suivantes. Pour la répétition chronométrée, construire les images avant le chrono.

## Arrêt

```sh
docker compose --profile kafka --profile monitoring --profile app down
```

Ajouter `--profile superset` si Superset a été démarré. `down -v` supprime aussi les volumes Docker (durée de conservation décidée par A, voir la [gouvernance](gouvernance.md#1-données-réelles-utilisées)).

## Relevé de la répétition (B, 15 décembre 2026)

Répétition de bout en bout de B, reportée ici depuis son [commentaire sur la PR #63](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/63#issuecomment-7748974025) pour que le rapport ne dépende pas d'un commentaire. Chaque étape est chronométrée du début de la commande à l'obtention du résultat attendu. Le jeu de test (novembre et décembre 2024) n'a jamais été lu ni scoré.

| Champ | Valeur |
| --- | --- |
| SHA exécuté | `116f3fc` (PR #63, base `main` `79ffd1e`) |
| Machine | 16 CPU, 20 Go de RAM côté WSL2, Ubuntu 26.04, Docker 29.2.1 |
| Date | 15 décembre 2026 |
| Contexte | rejeu, scoring et alertes exécutés dans l'image `vols-airflow` (pas de Java ni de Spark dans le WSL de B) |

| Étape | Durée | Résultat observé | Écart avec le résultat attendu |
| --- | --- | --- | --- |
| 1 · Démarrage Compose (kafka, monitoring, app) | 62,3 s | 6 services démarrés, `check_kafka` réussi | aucun |
| 2 · Rejeu (98 départs) | 61,7 s | 98 départs sur le topic `vols` ; producteur seul : 46,75 s | le script annonçait 20 s (mesure de A) : corrigé en « environ 47 s » |
| 3 · Scoring et alertes (5 546, 1 041, 1 041) | 510,0 s | 5 546 scores ; 1 041 alertes dans Delta et 1 041 messages Kafka validés | aucun sur les comptes |
| 4 · Grafana | 23,9 s, dont 20 s d'attente | broker à 1, `vols` à 98, offset de `alertes` à 1 057 (1 041 messages et 16 marqueurs de transaction), job Spark à 0 | aucun : le 0 est normal avec `--available-now` |
| 5 · Superset (5 panneaux, coût 1 642 551) | non chronométrée, vérification visuelle | 5 panneaux, coût « 1 642 551 », précision 30,03 % et rappel 48,20 %, aucun bloc coupé à 1440 × 900 | aucun |
| 6 · Application opérateur | 2,2 s | 5 546 correspondances évaluées, 12 aéroports, 1 041 élevé, 801 moyen, 3 704 faible ; détail et 8 alternatives « disponibilité non vérifiée » | aucun |
| Total | 739 s avec les comptages, 660 s sans | | |

Lecture du total : les 660 s sont la somme des étapes 1, 2, 3, 4 et 6 ; l'étape 5 n'est pas chronométrée. Les 739 s ajoutent le temps des comptages de contrôle (scores, alertes, messages Kafka). Le scoring (510 s, rejeu de 5 546 paires en `--available-now`) domine ; le scoring continu sur la Gold complète est plus lent encore, voir la limite de l'étape 3 et [monitoring](monitoring.md). Les corrections demandées par cette répétition (graphique de coût recréé à chaque provisionnement, rangement du zip de l'extrait) ont été revérifiées par B sur le commit `5912e56`. La démonstration se fait sur un volume Superset neuf : le format du taux total ne se met pas à jour sur une instance déjà provisionnée.

Une durée non mesurée reste « non mesuré » ; un test ou une étape ignorés laissent le contrôle à effectuer sur la machine équipée.
