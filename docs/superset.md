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

## Reste à faire (critères de #42 non couverts)

- **Risque élevé** : la Gold n'a pas de score. Le taux affiché est le taux observé de `missed`, pas la part des paires au-dessus du seuil 0,143. À remplacer par le score une fois la Gold scorée.
- **Précision et rappel au seuil** : à lire dans les métriques MLflow ou la sortie d'évaluation de B.
- **Coût métier** : aucun coût d'une alerte inutile ni d'un passager abandonné n'est défini dans le dépôt.
- **Délai alerte à arrivée prévue** : le schéma des alertes n'a pas d'instant d'émission.
- **Alternatives par correspondance** : aucune source avant l'application opérateur (#44).
- **Cube** : `--cube <dossier du cube>` charge `risk_cube` (voir plus bas). Essayé sur l'échantillon, puis sur la Gold complète chez Youssef (voir la section d'essai en fin de document).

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

Reste à vérifier après cette étape : les cinq critères listés plus haut et le temps de chargement du tableau sur la volumétrie complète.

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

L'export, `--cube` et le tableau de bord ont fonctionné. Limites connues : la mémoire du driver pendant l'export et le temps de chargement du tableau de bord n'ont pas été mesurés. Les cinq critères de #42 listés plus haut restent non couverts.
