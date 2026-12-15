# Dashboard métier Superset (phase 5, lot 2)

Échafaudage validé sur l'échantillon Gold de 5 000 lignes. Il doit être revalidé sur la Gold complète avant d'être déclaré terminé.

Superset ne lit pas Delta. Seuls des agrégats passent par une base Postgres de service.

Table `daily_hub_risk` : une ligne par jour UTC de décision (`in_crs_dep_ts_utc`), hub et `split`, avec `pairs` (toutes les paires), `labelled_pairs` (paires avec label), `missed_pairs` (correspondances ratées parmi les labellisées) et `missed_rate` = `missed_pairs / labelled_pairs`, vide si aucune paire n'a de label. Les graphiques additionnent tous les splits : filtrer sur `split` pour un taux par split.

```powershell
docker compose --profile superset up -d --build
python -m src.analytics.export_serving --gold data/sample-gold/ml_connection_features
python "$PWD/docker/superset/provision.py"
```

Superset : http://127.0.0.1:8088 (`admin`, mot de passe `SUPERSET_ADMIN_PASSWORD`, `admin` par défaut en local uniquement). Dépendances de l'export : `requirements-serving.txt`. `provision.py` est relançable sans créer de doublon.

## Fait

- Taux de correspondances ratées par jour et par aéroport, et taux total. Le taux exclut les paires sans label.
- Part prédite en risque élevé par hub, octobre 2024 uniquement (validation), test non scoré (décision 1). Charger d'abord la table depuis les scores, puis relancer `provision.py` :

  ```powershell
  python -m src.analytics.export_serving --scores "$run/gold/connection_scores_valid"
  ```
- Précision et rappel au seuil gelé : bloc de texte dont les chiffres sont lus dans `config/model_validation_v1.json` par `provision.py`, jamais saisis à la main.
- Coût relatif : graphique sur la table `model_cost_validation`, une ligne `tp, fp, fn, tn, threshold, run_id` chargée par `export_serving --cost <fichier JSON>`. L'export refuse un fichier d'un autre run ou d'un autre seuil que `config/thresholds.yaml`, et ne lit ni la Gold ni les scores. Sans la table, `provision.py` saute ce graphique et l'indique. Le fichier est fourni par B à partir de la validation d'octobre 2024 (`tn` = paires labellisées − tp − fp − fn) :

  ```powershell
  python -m src.analytics.export_serving --cost cost_validation.json
  ```
- Délai alerte vers arrivée : bloc « non mesurable aujourd'hui », sans chiffre.
- Alternatives : bloc qui renvoie à l'application opérateur (#44), disponibilité non vérifiée.

## Décisions de A pour les cinq critères de #42

Les cinq décisions sont tranchées (n°1 validée par B sur la validation d'octobre 2024). Case cochée = **décision prise**. Les cinq panneaux sont livrés ; la mention « Panneau » dit ce qui est affiché. Les chiffres de la validation viennent de A et B ; ils ne sont pas recalculés dans ce dépôt.

- [x] **Risque élevé par aéroport et par jour** (décision 1). Élevé : score ≥ 0,143 (seuil gelé). Moyen : 0,07 inclus à 0,143 exclu. Faible : < 0,07. Mêmes bornes que les écrans de #44. Validation octobre 2024 :

  | Niveau | Part des correspondances | Taux observé de ratées |
  | --- | ---: | ---: |
  | Élevé | 7,90 % | 30,0 % |
  | Moyen | 7,85 % | 9,2 % |
  | Faible | 84,25 % | 2,0 % |

  « Faible » ne veut pas dire « sûr » : 36 % des correspondances ratées tombent en faible. Le taux observé de la Gold reste un panneau **séparé** du risque prédit. Panneau : « Part prédite en risque élevé par hub — octobre 2024 uniquement (validation), test non scoré », sur la table `daily_hub_levels` (`SUM(high_pairs) / SUM(scored_pairs)` par hub, filtre `split = valid`), précédé d'un bloc qui rappelle la mention et les bornes. Il a son propre dataset et son propre graphique : il n'est jamais combiné avec le taux observé de `daily_hub_risk`. La table vient des seuls scores de validation (`export_serving --scores`) : ni Gold, ni label, ni test. Sans cette table, `provision.py` ne crée que les panneaux du taux observé et l'indique.
- [x] **Précision et rappel au seuil** (décision 2). Source : validation octobre 2024 du run gelé `2030ee9f`, au seuil 0,143 : précision 30,03 %, rappel 48,20 %. Jamais le jeu de test, et jamais les 0,3006 et 0,4793 du run de recette de Youssef (seuil 0,144, autre run). Panneau : bloc de texte avec les chiffres de `config/model_validation_v1.json`, source citée.
- [x] **Coût métier** (décision 3). Hypothèse de démonstration explicite : faux positif × 1 et faux négatif × 6, car (1 − 0,143) / 0,143 ≈ 6,0, soit « une correspondance manquée ≈ 6 fois une fausse alerte ». C'est une hypothèse **post-hoc** : elle ne justifie pas l'origine du seuil, qui a été choisi par contrainte (rappel maximal avec une précision d'au moins 0,30). Aucun coût en euros n'est défini. Panneau : coût relatif `SUM(fp) × 1 + SUM(fn) × 6` sur `model_cost_validation`, présenté comme hypothèse post-hoc.
- [x] **Délai entre l'alerte et l'arrivée prévue de l'entrant** (décision 4). Non mesurable aujourd'hui : le schéma des alertes n'a pas d'instant d'émission. Le futur panneau indiquera « non mesurable » et n'affichera aucun chiffre. Proposition pour un lot ultérieur : ajouter `emitted_at` en UTC, en temps événementiel. Panneau : bloc « non mesurable », sans chiffre.
- [x] **Alternatives par correspondance** (décision 5). Source : l'extrait figé du rejeu du 1er juillet 2024, servi par l'API de #44 (vols postérieurs du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC). Aucune source factice dans Superset. Panneau : bloc qui renvoie à l'application opérateur, disponibilité non vérifiée.

Autre point : **cube**. `--cube <dossier du cube>` charge `risk_cube` (voir plus bas). Essayé sur l'échantillon, puis sur la Gold complète chez Youssef (voir la section d'essai en fin de document).

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Aucun critère n'est validé tant que ces étapes n'ont pas été faites sur la Gold complète. La table complète du run Airflow de la recette #47 contient 91 714 847 paires.

L'export lit la Gold du run au format Delta avec Spark, à son dernier snapshot (la version est affichée), agrège par jour UTC, hub et split, puis ne transfère que les agrégats vers Postgres. La Gold n'est jamais chargée en mémoire dans pandas. Si `--gold` n'est pas une table Delta (échantillon Parquet), pandas est utilisé.

```powershell
$run = "data/airflow/runs/<hash>"   # remplacer <hash> par le dossier du run (voir docs/monitoring.md)
docker compose --profile superset up -d --build --wait
python -m src.analytics.export_serving --gold "$run/gold/ml_connection_features" --spark-memory 4g
python "$PWD/docker/superset/provision.py"
```

`$run` est la racine du run Airflow, `data/airflow/runs/<hash>/` (voir `docs/monitoring.md`) ; la variable est à redéfinir dans chaque nouveau terminal PowerShell. Java et `requirements-ml.txt` sont nécessaires pour la lecture Delta.

`provision.py` se lance par son chemin absolu : le chemin relatif a échoué chez Youssef (`FileNotFoundError`). `$PWD` vaut la racine du dépôt.

### Export dans le conteneur `vols-airflow`

L'export de la Gold complète tourne dans un conteneur de l'image `vols-airflow` (Java, Spark et Delta y sont déjà). Deux limites de l'image :

- `psycopg` (et SQLAlchemy) n'y sont pas installés, et `/opt/vols-venv` n'est pas inscriptible par l'uid 1000.
- L'adresse par défaut de la base (`127.0.0.1:5433`) vise l'hôte : dans le conteneur, passer `--url` ou `SERVING_DB_URL` avec l'adresse du service `serving-db` sur le réseau Compose.

Choix : **documenter l'installation plutôt que modifier l'image.** L'image est celle de l'orchestration (#47, déjà fusionnée) et l'export est un usage ponctuel ; ajouter `psycopg` à chaque build Airflow pour cela n'est pas justifié. L'installation est à refaire à chaque lancement d'un conteneur jetable :

```sh
/opt/vols-venv/bin/pip install --target /tmp/pydeps -r requirements-serving.txt
PYTHONPATH=/tmp/pydeps:/opt/vols /opt/vols-venv/bin/python -B -m src.analytics.export_serving --gold "$RUN/gold/ml_connection_features" --spark-memory 4g --url "postgresql+psycopg://vols:<mot de passe>@serving-db:5432/vols"
```

Si l'export devient une étape récurrente, l'ajout à l'image sera le bon endroit ; ce serait un changement séparé de l'orchestration.

Option séparée : le cube. `--cube` attend le dossier qui contient `risk_cube/`, soit `$run/gold/cube/<splits>` (`train` par défaut), écrit par `python -m src.analytics.cube`.

```powershell
python -m src.analytics.export_serving --gold "$run/gold/ml_connection_features" --cube "$run/gold/cube/train"
```

Résultats attendus :

- `daily_hub_risk` contient une ligne par jour UTC, hub et split du périmètre 2024. `SUM(pairs)` est égal au nombre de lignes de la Gold complète (91 714 847 pour la recette) et `SUM(labelled_pairs)` lui est inférieur ou égal.
- `SUM(missed_pairs) / SUM(labelled_pairs)` dans Postgres est égal au grand nombre du tableau, et au même calcul fait avec Spark sur le même snapshot Delta.
- Le graphique par jour et par aéroport affiche toutes les dates du périmètre, sans trou inexpliqué.

Essayé sur l'échantillon (table Delta écrite à partir de l'échantillon, résultat identique à celui de pandas ; `--cube` avec un cube généré depuis l'échantillon), puis sur la Gold complète chez Youssef (voir la section d'essai en fin de document). Reste à mesurer : la mémoire du driver.

Reste à vérifier après cette étape : les panneaux des cinq critères, une fois créés, et le temps de chargement du tableau sur la volumétrie complète.

## Essai de recette sur la Gold complète (Youssef, #50 @ d61c6f6)

| Mesure | Valeur |
| --- | --- |
| Paires lues (Gold du run Airflow) | 91 714 847 |
| Export `daily_hub_risk` | 22 min 32 s |
| Lignes de `daily_hub_risk` | 4 392 |
| Taux global de correspondances ratées | 0,072556 |
| Commande `export_serving --gold ... --cube $run/gold/cube/train` (durée totale) | 16 min 8 s |
| Lignes de `risk_cube` | 2 338 |

Attribution des durées, d'après le rapport de Youssef : les 16 min 8 s sont la durée de la commande d'export lancée avec `--cube`, qui **relance l'export complet** (agrégation Spark de `daily_hub_risk`, puis chargement de `risk_cube`). Elles ne mesurent ni la génération du cube par `python -m src.analytics.cube` (durée non rapportée), ni l'import de `risk_cube` seul (non séparé). L'écart avec les 22 min 32 s du premier export n'est pas expliqué.

L'export, `--cube` et le tableau de bord ont fonctionné. Limites connues : la mémoire du driver pendant l'export et le temps de chargement du tableau de bord n'ont pas été mesurés. Les panneaux des cinq critères de #42 ont été ajoutés ensuite (section « Fait ») ; leur rendu reste à valider sur les données de B.
