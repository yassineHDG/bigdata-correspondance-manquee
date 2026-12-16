# 3. Architecture Lambda et recette

*Lot 2 · rédaction B · cible : 2 pages. Références `[Rn]` : voir [references-lot2.md](references-lot2.md). Complication du CDC traitée : 7 (simulation par rejeu, reprise) et architecture de la complication 5 (parité batch / streaming, preuve en section 4).*

## 3.1 Deux chemins, un module de features, une réconciliation en Gold

L'architecture suit le patron Lambda demandé par le cahier des charges : un chemin **batch** qui reconstruit et entraîne sur tout l'historique, un chemin **streaming** qui score les correspondances au fil d'un rejeu, et un calcul de variables **partagé** entre les deux [R1][R4].

**F1 · Flux de données de la plateforme (figure de conception, aucune valeur mesurée)**

```mermaid
flowchart LR
  BTS[BTS 2024] --> B
  METAR[METAR IEM] --> B
  subgraph Batch [Chemin batch : Spark et Delta Lake]
    B[Bronze] --> S[Silver] --> G[Gold features]
    G --> CUBE[Cube Spark SQL]
    G --> TR[Entraînement GBT]
  end
  TR --> REG[(Registre MLflow : modèle v1)]
  S --> RP[Producteur de rejeu]
  subgraph Stream [Chemin streaming : Kafka et Structured Streaming]
    RP --> KV[(Topic vols)]
    KV --> SC[Scoring en flux]
    SC --> GS[Gold : scores et alertes]
    GS --> AL[Job d'alertes]
    AL --> KA[(Topic alertes)]
  end
  REG --> SC
  FEAT{{Module commun de features}} -.-> G
  FEAT -.-> SC
  G --> PG[(Postgres de service)]
  CUBE --> PG
  G --> SB[Scoring batch de validation d'octobre 2024]
  REG --> SB
  SB --> PG
  PG --> SUP[Superset]
  KA --> GRA[Grafana via Prometheus]
  GS -.-> EX[Extrait figé du rejeu, hors Git] --> API[API de lecture] --> APP[Application opérateur]
  AF[Airflow : DAG vols_batch] -.-> B
  AF -.-> TR
```

*Lecture : les flèches pleines portent les données, les flèches pointillées le calcul partagé, l'orchestration ou l'extraction figée : l'application opérateur lit un extrait figé du rejeu, pas la Gold en direct. Le même module `compute_connection_features` produit les variables de Gold (batch) et celles du scoring en flux [R4][R13]. Sources : [R1], [R4], [R12], [R13].*

- **Batch.** Les vols BTS et la météo METAR passent par Bronze, Silver (section 2) puis Gold, qui contient une ligne par correspondance labellisée ou non, avec 36 colonnes, partitionnée par année et mois UTC de T puis par hub [R3][R10]. Spark SQL en tire un cube d'agrégats (`src/analytics/cube_queries.sql`) et le GBT de Spark MLlib est entraîné sur les mois d'entraînement [R10].
- **Streaming.** Un producteur rejoue dans le topic Kafka `vols` les départs prévus d'une fenêtre de l'historique, ordonnés par instant de départ prévu, à vitesse accélérée (60 × dans la fenêtre de référence). Le message ne contient que des horaires **prévus** : heures réelles, météo et historiques restent hors du message. Un job Spark Structured Streaming score chaque correspondance dont le vol est l'entrant, avec le modèle v1 du registre MLflow, puis un second job écrit les alertes dans Gold avant de les publier dans le topic `alertes` [R4].
- **Réconciliation.** Les deux chemins se rejoignent dans Gold : les features calculées en flux, pour le même instant de décision, doivent être identiques à celles du batch. Un test de parité compare les deux sur une fenêtre figée du 1er juillet 2024 (12 h 00 inclus à 12 h 05 exclu UTC, 98 départs, 5 546 lignes, 31 colonnes) et **exige zéro écart** ; ses résultats sont présentés en section 4 [R4].
- **Orchestration.** Le DAG Airflow `vols_batch`, déclenché à la main, enchaîne `bronze`, `silver`, le contrôle de qualité Silver, `gold`, `gold_quality`, `cube`, `train_gbt` puis `model_ready`, avec une parité optionnelle, une tâche à la fois [R4][R12].

## 3.2 Le rejeu : ce qui est simulé et ce qui est garanti

Le rejeu **simule** un flux : les départs sont ceux de 2024, rejoués plus vite que le temps réel. Le watermark, en temps événementiel UTC, est à cinq minutes derrière le départ prévu le plus avancé observé ; les événements au-delà peuvent être écartés et comptés [R4]. Malgré les pannes (complication 7), il ne doit y avoir ni perte ni doublon :

- les scores sont écrits dans Delta avec l'identité de la requête et le numéro de micro-batch comme identifiant de transaction : un micro-batch rejoué est ignoré ;
- les alertes sont écrites dans Gold, puis publiées dans Kafka avec un journal compacté `alertes-publication` : la reprise republie ce qui manque sans émettre deux fois ce qui l'a été ;
- le test de reprise coupe les consommateurs avant la validation Spark, arrête le broker entre Delta et Kafka, puis compare le run repris à un témoin. Il attend 98 départs, 5 546 scores, 1 041 alertes Delta et 1 041 messages Kafka, sans perte ni doublon [R4].

## 3.3 Les splits de Gold

Le calendrier de validation est temporel et fixé en configuration : entraînement de janvier à septembre 2024, validation en octobre, test en novembre et décembre [R10].

| Split | Mois UTC de T | Paires |
| --- | --- | ---: |
| Entraînement | 1 à 9 | 68 527 089 |
| Validation | 10 | 8 464 164 |
| Test | 11 et 12 | 14 723 594 |
| **Gold complète** | | **91 714 847** |

Sur les 91 716 902 paires de Silver, 2 055 sont exclues de Gold : leur T tombe le 1er janvier 2025 en UTC, et un split fondé sur le seul numéro de mois les aurait placées dans l'entraînement, après la période de test [R3]. `src/ml/check_gold.py` arrête le pipeline si le schéma, le total, un split, les mois d'un split ou l'année de T s'écartent de ces valeurs [R10]. Le **jeu de test** ne sert ni à l'entraînement ni au réglage du seuil (section 4).

## 3.4 Recette batch complète et démonstration : deux exécutions distinctes

**Recette batch complète** : un run complet de `vols_batch` a été exécuté chez B, sous WSL, avec les données sur le disque Windows D:, puis co-signé par C. Il a nécessité deux essais pour `gold_quality` et `train_gbt` et une relance de `model_ready` seul après correctif [R11][R12].

**T2 · Recette batch complète, run `review_05a262f_full_youssef_20261210_185516` (statut Success)**

| Tâche | Durée | Remarque |
| --- | ---: | --- |
| `bronze` | 19 min 19 s | périmètre de mesure différent de celui de la section 2.2 |
| `silver` | 46 min 20 s | |
| `gold` | 2 h 19 | |
| `gold_quality` | 1 h 04 | second essai |
| `cube` | 45 min 39 s | |
| `train_gbt` | 11 h 12 | second essai |
| `model_ready` | 5,3 s | relance seule après correctif |

*Lecture : durées de l'exécution documentée, non nominales, à ne pas additionner (deux tâches sont des seconds essais). Le run MLflow de la recette est `42883f64…` (seuil 0,144, `test_evaluated=false`) ; il est **distinct du run gelé** `2030ee9f…` (seuil 0,143), seul à porter les résultats des sections 4 et 5. Source : commentaire de B sur la PR #47 [R11] ; journaux Airflow bruts non relus.*

**Recette streaming et démonstration** : la chaîne rejeu → scoring → alertes a aussi tourné sur le run complet : 1 041 messages lus en `read_committed` sur `alertes` pour 1 041 lignes Delta, et un offset de 1 057 (1 041 messages et 16 marqueurs de transaction), qui mesure l'activité du topic et non un nombre d'alertes [R8]. Le scoring en flux **n'a pas tenu le rythme** du déclencheur de 10 s : un lot a pris 375 s pour 98 départs, cause non analysée [R8]. La démonstration utilise donc `--available-now`. La répétition de bout en bout du 15 décembre 2026 a duré **739 s avec les comptages de contrôle et 660 s sans** (étapes 1, 2, 3, 4 et 6 ; l'étape 5, Superset, n'est pas chronométrée), dont 510 s pour le scoring et les alertes, exécutés dans l'image `vols-airflow` [R7].

La démonstration (environ 11 à 12 minutes) et la recette (plusieurs heures) répondent à deux questions différentes : la première montre le parcours de bout en bout sur un rejeu de cinq minutes, la seconde établit que le pipeline batch s'exécute de bout en bout sur la Gold complète.
