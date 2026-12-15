# Suivi de conformité au cahier des charges

Les chemins ci-dessous désignent les emplacements prévus. Renseigner les preuves et liens de PR au fil des phases.

| Exigence du §2 | Emplacement prévu | Preuve attendue |
| --- | --- | --- |
| Infrastructure Kafka | [Kafka local](../README.md#kafka-local) | [Test](../tests/test_check_kafka.py). Fumée sur broker dédié avec scripts/check_kafka.py. |
| Producteur de rejeu | [Rejouer les départs historiques](../README.md#rejouer-les-départs-historiques) | [Test](../tests/test_kafka_replay_producer.py). 98 départs attendus. |
| Scoring en flux | [Scoring du rejeu](../README.md#scoring-du-rejeu) | [Test](../tests/test_scoring_streaming.py). 5 546 scores et suivi de late_events_dropped. |
| Alertes opérateur | [Alertes du rejeu](../README.md#alertes-du-rejeu) | [Test](../tests/test_publish_alerts.py). 1 041 alertes dans Gold et dans Kafka. |
| Parité Lambda (§3.4, complication 5) | [Parité batch et streaming](../README.md#parité-batch-et-streaming) | [Test](../tests/test_parity.py). Snapshots Silver v0 et Gold v3 épinglés par empreintes SHA-256. Zéro écart avant scoring. |
| Reprise du rejeu (§5, complication 7) | [Reprise du rejeu](../README.md#reprise-du-rejeu) | [Test](../tests/test_streaming_recovery.py). Transactions Delta par requête et micro-batch. Journal Kafka compacté. Comparaison exacte au témoin après trois interruptions, zéro perte ni doublon. |
| Lakehouse et qualité | `src/lakehouse/`, `src/lakehouse/quality/` | Tables Delta interrogeables et rapport Great Expectations |
| Analytics | `src/analytics/cube_queries.sql`, `src/analytics/cube.py` | Requêtes Spark SQL sur Gold, agrégats dans `data/gold/cube/` |
| Machine learning | `src/ml/`, `src/common/` | Pipeline GBT, découpage temporel, métriques et baseline |
| MLOps (§2, §7, §8) | [DAG Airflow](../README.md#dag-airflow) et [MLflow](../README.md#exécution-complète-sur-la-machine-de-a) | [Graphe et garde-fous](../tests/test_airflow_dag.py), mode échantillon Gold et recette complète avec co-signature A+C. |
| Restitution | Superset, Grafana, `api/`, `frontend/` | Trois restitutions démontrables en direct. Superset : cinq panneaux ([superset](superset.md), #42 fermée) ; application opérateur #44 sur un extrait figé du rejeu du 1er juillet 2024 |
| Gouvernance | [Gouvernance et RGPD](gouvernance.md), [catalogue Gold](dictionnaire-gold.md), [dictionnaire Silver](dictionnaire-silver.md) | Dictionnaire de données, sécurité et chapitre RGPD, finalisés en phase 5 (#45) |

## Recette de phase 4

Voir la [checklist de démonstration](demo-phase4.md) et le [relevé des essais](essais-phase4.md).

| Complication du §5 | Contrôle |
| --- | --- |
| 1 · Label | [Définition](definition-correspondance.md) et [cas limites](../tests/test_label.py). |
| 2 · Fuite | [Features autorisées](features-autorisees.md) et [tests anti-fuite](../tests/test_no_leakage.py). |
| 3 · Déséquilibre | [Pipeline et baseline](../tests/test_ml_pipeline.py) et [tests du seuil gelé](../tests/test_training.py). |
| 4 · Propagation et fuseaux | [Contrôles Silver et METAR](../tests/test_silver.py) et [rotation et historiques](../tests/test_features.py). |
| 5 · Parité Lambda | [Snapshots figés](../tests/test_parity.py). Zéro écart attendu sur 31 colonnes. |
| 6 · Volumes et mémoire | [Configuration Spark](../config/spark.yaml), [périmètre Gold](../tests/test_gold.py) et [mesures par machine](essais-phase4.md). |
| 7 · Simulation par rejeu | [Test du producteur](../tests/test_kafka_replay_producer.py) et [reprise](../tests/test_streaming_recovery.py). |

### Vérifications opérateur

Le lot 4 publie une proposition sans exécuter de rebooking. L'application opérateur et l'API de lecture (#44) sont sur `main` ; la recette de la complication 8 est tenue dans la section de la phase 5 ci-dessous.

- [ ] Le bouton affiche « Proposer à l’opérateur » et ne déclenche aucune réservation.
- [ ] Les alternatives affichent « disponibilité non vérifiée ».
- [ ] Les correspondances sur billets séparés sont signalées « non protégées ».

## Phase 1 — périmètre et volumes (§4.1 et §11.2)

Le [périmètre versionné](../config/perimeter.yaml) couvre l’année 2024,
les compagnies déclarantes BTS AA, DL et UA et les douze hubs retenus.
Un vol entre dans le périmètre si son code `Reporting_Airline` est
retenu et si `Origin` ou `Dest` est un hub. Un vol entre deux hubs
compte une seule fois.

La V1 exclut les vols régionaux déclarés sous un autre code BTS, même
s’ils sont commercialisés sous une marque partenaire. Cette limite peut
réduire la couverture des correspondances et des rotations.

Les volumes seront mesurés à l’ingestion, par mois et pour l’année
complète, sur trois populations : lignes BTS lues, lignes après le filtre
compagnie et lignes après le filtre hub. Le dernier compte sera rapproché
du nombre de lignes de vols dans Bronze. Pour chaque mois et pour l'année entière, calculer le taux de réduction global en pourcentage avec `100 × (1 − lignes après filtre hub / lignes BTS lues)`. Si aucune ligne BTS n'a été lue, indiquer « non calculable ». Pour chaque exécution, mesurer la durée entre le début de la lecture BTS et la fin de l'écriture des vols dans Bronze.


### Reproduire l’ingestion Bronze

Depuis la racine du dépôt, utiliser Python 3.12 et Java 17 (sous WSL
sur Windows pour l’exécution de référence), puis lancer les commandes
suivantes avec les 12 ZIP BTS sous `data/bts/` et l’archive METAR des hubs
sous `data/metar/asos.csv`.

```bash
python -m pip install -r requirements-ingestion.txt
python -B -m src.lakehouse.bronze --spark-memory 2g
```

Le job traite un ZIP par mois. Il conserve les champs nommés des fichiers
sources et vérifie que le champ final sans nom des CSV BTS est vide. Les
deux tables Delta se trouvent dans `data/bronze/flights/` et
`data/bronze/metar/`. Chaque ligne porte `ingested_at` (UTC) et `source`.
Le rapport local `data/bronze/report.json` conserve les compteurs et la
correspondance aéroport-station.

Les stations d’origine sont vérifiées dans le [catalogue IEM](https://mesonet.agron.iastate.edu/sites/networks.php),
complété par la [correspondance IATA/ICAO NOAA](https://aviationweather.gov/data/api/).
L’archive initiale des hubs `data/metar/asos.csv` a été exportée en UTC
(`tz=UTC`), comme les fichiers METAR complémentaires mis en cache sous
`data/metar/2024/`. Une relance avec le même périmètre et les
mêmes fichiers utilise les mêmes identifiants de transaction Delta par
source. La réconciliation compare les comptes par fichier source après
lecture des deux tables.

### Volumes BTS 2024 mesurés

| Mois | Lignes BTS lues | Après filtre compagnie | Après filtre hub | Réduction globale |
| --- | ---: | ---: | ---: | ---: |
| 2024-01 | 547 271 | 210 585 | 179 909 | 67,13 % |
| 2024-02 | 519 221 | 202 922 | 173 763 | 66,53 % |
| 2024-03 | 591 767 | 229 856 | 196 507 | 66,79 % |
| 2024-04 | 582 185 | 225 072 | 191 447 | 67,12 % |
| 2024-05 | 609 743 | 239 302 | 203 988 | 66,55 % |
| 2024-06 | 611 132 | 237 651 | 200 717 | 67,16 % |
| 2024-07 | 634 613 | 246 050 | 207 629 | 67,28 % |
| 2024-08 | 619 025 | 242 299 | 204 394 | 66,98 % |
| 2024-09 | 582 622 | 229 466 | 194 733 | 66,58 % |
| 2024-10 | 615 497 | 243 515 | 206 904 | 66,38 % |
| 2024-11 | 575 404 | 222 163 | 189 498 | 67,07 % |
| 2024-12 | 590 581 | 225 050 | 192 339 | 67,43 % |
| **Année 2024** | 7 079 061 | 2 753 931 | 2 341 828 | 66,92 % |

Le compte annuel après filtre correspond aux **2 341 828 lignes** relues dans Bronze.
Ingestion fraîche avec les deux tables Bronze absentes au démarrage :
**204,09 s**, mesurées juste avant la première extraction du CSV BTS
et juste après la dernière écriture Delta des vols. La préparation des
filtres, l’affichage des compteurs et le nettoyage du dossier temporaire
sont hors chronométrage. Les journaux montrent 12 nouvelles écritures
Delta de vols. La relance idempotente de **89,03 s** a ignoré les
transactions déjà présentes.


### Couverture METAR mesurée

**1 737 433 observations** relues dans Bronze, issues de 12 CSV
d’archives IEM. Les **165 stations** couvrent les 12 hubs et les 153
origines hors hubs retenues. Chaque station a des observations dans les
douze mois 2024. Les 1 980 couples station–mois attendus ont été vérifiés
dans Bronze. La clé `metar_missing_station_months` de `report.json`
contient une liste vide. Le catalogue historique IEM a confirmé les anciens
identifiants FCA → GPI et PBI → DJT. Aucune origine ne reste sans station
vérifiée et chaque station a renvoyé des observations. La disponibilité
d’une observation avant l’instant de décision T pour chaque vol sera
mesurée lors de la jointure Silver.

### Vérification de la relance

Après avoir complété les deux archives issues d’alias, une relance de la
même commande a redonné les mêmes volumes mensuels et annuels et les
mêmes comptes par source. Les deux tables ont conservé chacune leurs
12 commits Delta, avec journaux JSON identiques par SHA-256.

## Phase 2 — build Silver (§3.3 et complications 1 et 4)

Le [dictionnaire Silver](dictionnaire-silver.md) décrit les tables,
les horodatages, la rotation et les contrôles. Depuis la racine du dépôt,
avec Java 17, les tables Bronze existantes et les instantanés de
référentiel sous `data/metar/metadata/` :

```bash
python -m pip install -r requirements-silver.txt
export PYSPARK_PYTHON="$(command -v python)"
python -B -m src.lakehouse.silver --spark-memory 2g
```

Le build publie les sorties et le rapport dans `data/silver/` après
validation. Pour reproduire l’exécution avec une sortie déjà présente,
utiliser `--data-dir` sur une copie locale du Bronze et du référentiel
dans un répertoire de données dont la table Silver est absente.
L’exécution de référence a utilisé une copie des entrées sur un disque
Linux WSL avant de transférer les sorties dans `data/silver/`.

| Source | Lignes Bronze | Admis dans Silver ou pour la jointure | Rejets journalisés |
| --- | ---: | ---: | ---: |
| Vols | 2 341 828 | 2 337 474 | 4 354 |
| METAR | 1 737 433 | 1 737 433 | 0 |

Great Expectations et les tables de rejets concordent. Les
4 354 rejets de vols sont tous associés au
motif `unresolved_scheduled_times`. Les sorties locales
`gx_flights.json`, `gx_metar.json` et `report.json` conservent le
détail, avec une table Delta de rejets par source.
Le contrôle `gx_metar_join.json` vérifie avant l’écriture Delta que
chaque rapport associé précède strictement `T` et que chaque rapport
de l’association horaire appartient à l’heure UTC de `T`. Il publie
les absences séparément pour les deux associations, à l’origine et
au hub. Une association invalide bloque l’écriture.

| Mesure 2024 | Numérateur / dénominateur | Taux |
| --- | ---: | ---: |
| Labels positifs parmi les paires labellisées | 6 565 693 / 90 490 305 | 7,2557 % |
| Paires admissibles sans label, entrant annulé | 1 221 101 / 91 716 902 | 1,3314 % |
| Paires admissibles sans label, heure réelle non établie | 5 496 / 91 716 902 | 0,0060 % |
| Vols Bronze sans `Tail_Number` renseigné | 11 495 / 2 341 828 | 0,4909 % |
| Vols Silver entrants sans METAR avant `T` à l’origine | 0 / 1 395 411 | 0,0000 % |
| Vols Silver entrants sans METAR avant `T` au hub | 0 / 1 395 411 | 0,0000 % |
| Vols Silver entrants sans METAR avant `T` dans la même heure UTC à l’origine | 1 202 649 / 1 395 411 | 86,1860 % |
| Vols Silver entrants sans METAR avant `T` dans la même heure UTC au hub | 1 202 367 / 1 395 411 | 86,1658 % |

Les 1 395 411 vols Silver entrants ont une station associée
aux deux extrémités et un rapport strictement antérieur à `T` pour
chacune. Ce premier indicateur couvre aussi les rapports des heures
UTC précédentes. Pour un départ prévu à `10:00Z`, par exemple,
un rapport de `09:55Z` compte comme antérieur à `T` et l’association
horaire reste vide.

Les taux horaires ont été mesurés en rejouant la jointure sur les
2 337 474 vols Silver 2024 et les observations Bronze, avec le même
contrôle Great Expectations que dans le build ci-dessus. Le contrôle
a vérifié l’ensemble des vols et relevé zéro association invalide.

## Phase 3 — adaptateur batch Gold, partie A

L’adaptateur projette les colonnes de Silver, construit les faits historiques
et appelle `compute_connection_features` selon le [contrat d’interface](interface-features.md).
Il joint ensuite les cibles Silver et écrit `data/gold/ml_connection_features`
en Delta, partitionnée par année et mois UTC de `T`, puis par hub. Le split
reprend le calendrier du contrat ML. Les lectures et écritures gardent la
mémoire Spark bornée. Une sortie Gold existante bloque une nouvelle écriture.

### Disponibilité des statuts d’annulation

La règle V1 date `cancellation_status` à `crs_arr_ts_utc + 24 h` pour tout
statut connu. Il s’agit d’une convention, car Silver ne date pas la publication
du statut. Les départs et les retards d’arrivée sont disponibles à leurs
instants réels dans ce rejeu. L’affectation finale BTS sert de référence pour
la rotation en V1. Elle peut refléter une réaffectation connue après `T`, ce
qui doit être documenté côté ML. Le test de l’arrivée réelle de `P` avant `T`,
DepDel15, les codes TS/VCTS et le traitement des valeurs METAR relèvent du
module de B. L’adaptateur transmet les faits et les rapports d’origine.

```bash
python -B -m src.lakehouse.gold --spark-memory 2g --coverage-only \
  --coverage-at 2024-09-30T12:00:00Z --coverage-at 2024-10-01T12:00:00Z \
  --coverage-at 2024-11-01T12:00:00Z
```

`data/gold/cancellation-coverage.json` compte les statuts datables de Silver.
Pour chaque `T` de contrôle, il rapporte aussi la couverture par route dans
les 30 dates civiles complètes avant `T` dans le fuseau de l’aéroport de départ. Le numérateur
compte les statuts disponibles strictement avant `T`. Le dénominateur compte
tous les vols Silver de la route dans la fenêtre. Ces points de contrôle
évaluent la disponibilité des statuts en amont du taux de vols annulés.

Sur la copie Silver 2024 sous WSL, les 2 337 474 vols ont un statut datable
selon cette convention. L’audit a duré 49,19 s avec une mémoire Spark bornée
à 2 Go. Voici les résultats agrégés pour les routes au départ des 12 hubs.

| T de contrôle (UTC) | Statuts disponibles / vols dans la fenêtre | Couverture |
| --- | ---: | ---: |
| 30 septembre 2024 à 12 h | 111 443 / 115 572 | 96,43 % |
| 1er octobre 2024 à 12 h | 112 309 / 116 385 | 96,50 % |
| 1er novembre 2024 à 12 h | 116 364 / 119 783 | 97,15 % |

La mesure porte sur trois fenêtres proches des découpages temporels.

Le module partagé a été intégré par la PR #28. La commande suivante produit
Gold avec le seuil V1 de 90 minutes.

```bash
python -B -m src.lakehouse.gold --data-dir data --spark-memory 2g --coverage-at 2024-09-30T12:00:00Z --coverage-at 2024-10-01T12:00:00Z --coverage-at 2024-11-01T12:00:00Z --max-metar-age-min 90.0
```

Le contrôle de couverture s’exécute avant l’écriture. Les cibles sont
ajoutées après l’appel du module.

Le périmètre Gold retient les correspondances dont le départ prévu de
l’entrant (`T`) est en 2024 UTC. Sur les **91 716 902** paires Silver,
**91 714 847** sont retenues et **2 055** sont exclues. Ces dernières ont
un `T` le 1er janvier 2025 en UTC. Le contrat ML définit l’entraînement
de janvier à septembre 2024, la validation en octobre et le test en
novembre et décembre. Un split fondé sur le seul numéro du mois placerait
ces paires de janvier 2025 dans l’entraînement après la période de test.
Le build journalise les trois comptes avant le calcul et publie la table
Delta uniquement après avoir vérifié que le nombre de lignes écrites
correspond au nombre retenu.

### Parité et échantillon pour C

Sur un même échantillon figé, chaque parcours exportera un répertoire
`features/` en Parquet et un `manifest.json` contenant `fixture_id`,
`max_metar_age_min` et `schema_version`. Placer ces livrables sous `batch/`
et `streaming/` dans `data/parity/`, puis lancer
`VOLS_PARITY_DIR=data/parity python -m pytest tests/test_parity.py`. Le test
exige les mêmes clés uniques, colonnes, types et valeurs, y compris les valeurs
nulles. La vérification complète attend les sorties batch et streaming du
même échantillon figé.

L’export suivant sera utilisable avec une table Gold validée. Il fige la
version Delta, sélectionne une partition et prend les premières clés dans
l’ordre de `connection_id`. Cet extrait est destiné aux tableaux de bord de C.

```bash
python -B -m src.lakehouse.gold_sample --year "$YEAR" --month "$MONTH" \
  --hub "$HUB" --rows "$ROWS" --spark-memory 2g
```

`data/sample-gold/` contient `ml_connection_features/`, `aggregates/`
(paires, labellisées et ratées regroupées par partition et split) et
`manifest.json`. Le gel définitif dépend d’une table Gold validée. Les sorties
et les échantillons sont sous `data/`, ignoré par Git.

## Phase 3 — cube analytique Spark SQL, partie B

Les requêtes versionnées sont dans `src/analytics/cube_queries.sql`.
`risk_cube` agrège Gold par `GROUPING SETS` : total, hub, compagnie du vol
entrant, hub et compagnie, route entrante (`in_origin` vers `hub`), route
sortante (`hub` vers `out_dest`), heure locale de départ du vol sortant, et
hub avec cette heure. La colonne `grain` nomme le niveau d’agrégation.
`monthly_hub` suit chaque mois UTC de `T`, seul et par hub.

Chaque niveau compte les paires, les paires labellisées et les
correspondances ratées. Il calcule aussi le taux de ratées sur les seules
paires labellisées, le retard moyen et le 90e centile à l’arrivée du vol
entrant, la part des paires dont le vol entrant arrive avec au moins 15 min
de retard et la marge moyenne. Le label et le retard réel restent en liste
noire comme features : le cube décrit des issues observées, il n’alimente pas
le modèle.

Toutes ces mesures sont pondérées par paire, pas par vol entrant distinct :
un vol entrant qui alimente plusieurs correspondances compte une fois par
paire. Le dénominateur de `in_late15_rate` regroupe les paires dont le retard
entrant est renseigné. Les mesures de retard décrivent donc le retard subi
par les correspondances, pas la ponctualité des vols entrants. Sur
l’échantillon Gold ATL de novembre, le calcul par paire donne 433/5 000
(8,66 %), contre 4/50 (8,00 %) en vols entrants distincts.

Par défaut, le cube lit seulement le split `train`, pour que l’analyse ne
regarde jamais les mois de test. Le filtre porte à la fois sur la colonne `split`
et sur les mois de partition de `SPLIT_MONTHS` (`src/ml/config.py`) : Gold
n’a pas de statistiques Delta pour `split`, seul le prédicat sur `month`
permet d’ignorer les fichiers des autres mois au scan. L’option `--splits train,valid,test`
produit les agrégats de l’année entière pour les tableaux de bord de C.

```bash
python -B -m src.analytics.cube --data-dir data --spark-memory 2g
python -B -m src.analytics.cube --data-dir data --spark-memory 2g --splits train,valid,test
```

La commande fige la version Delta de Gold et écrit chaque requête en Parquet
sous `data/gold/cube/<splits>/<requête>/`, avec un `manifest.json` qui donne
la version Delta, les splits et le nombre de lignes par requête. Une sortie
existante bloque une nouvelle écriture.

## Phase 5 — gouvernance et restitution (#45)

Statut : finalisé le 15 décembre 2026 sur `main` (commit `22db143`), à relire par B puis à valider par A. Les écrans de #44 (#57, #58) et les cinq panneaux de #42 (#60, #61) sont sur `main`.

| Complication du §5 | Contrôle | État |
| --- | --- | --- |
| 7 · Simulation par rejeu | [Limites de la simulation](gouvernance.md#limites-de-la-simulation-par-rejeu), bandeau permanent dans l'application opérateur | Vérifié : bandeau permanent (`frontend/src/Banner.tsx`) ; limites du rejeu mises à jour (fenêtre 12 h 00 à 12 h 05 exclue, extrait figé, validation d'octobre 2024 seule, délai non mesurable) |
| 8 · Le rebooking n'est pas une prédiction | [Absence de données de sièges](gouvernance.md#absence-de-données-de-disponibilité-des-sièges) | Vérifié dans le code de l'interface : « Proposer à l'opérateur » (`ScorePanel.tsx`), « disponibilité non vérifiée » et « non protégée » (`DetailView.tsx`), aucun « Rebooker ». Pas de donnée de places ni de droit à réacheminement ; aucun passager représenté |
| 9 · RGPD | [Chapitre en trois parties](gouvernance.md) | Durées de conservation décidées par A le 14 décembre 2026, inchangées. Balayage rejoué le 15 décembre 2026 sur `main` (`22db143`, sortie jointe à la PR #62) : aucune clé, donnée personnelle ni donnée lourde. Valeurs par défaut littérales de `docker-compose.yml` (mots de passe Grafana, Superset et base de service, clé Superset de démonstration) documentées comme valeurs locales de démonstration, décision de A du 15 décembre 2026 |

Panneaux Superset de #42 (état final : le taux observé, puis les cinq panneaux des critères de #60 et #61) :

| Critère | Panneau | Source |
| --- | --- | --- |
| Taux observé | taux de ratées par jour et par hub, et total | `daily_hub_risk`, déjà livré avant #60 |
| Risque élevé par hub | part prédite en risque élevé, octobre 2024 seulement | `daily_hub_levels` (#60) |
| Précision et rappel | 30,03 % et 48,20 % à 0,143, jamais le test | `config/model_validation_v1.json` (#61) |
| Coût métier | `fp × 1 + fn × 6`, hypothèse post-hoc, tp 187 136 / fp 435 963 / fn 201 098 / tn 7 579 008 | `model_cost_validation` (#61) |
| Délai alerte vers arrivée | « non mesurable aujourd'hui », aucun chiffre | schéma des alertes sans `emitted_at` (#61) |
| Alternatives | renvoi à l'application opérateur, disponibilité non vérifiée | API de #44 (#61) |

Script de la démonstration chronométrée (#46) : [demo-46.md](demo-46.md).

Dictionnaire de données : [catalogue Gold, scores, alertes, tables de service et API](dictionnaire-gold.md).
