# Dashboard métier Superset (phase 5, lot 2)

Échafaudage validé sur l'échantillon Gold de 5 000 lignes. Il doit être revalidé sur la Gold complète avant d'être déclaré terminé.

Superset ne lit pas Delta. Seuls des agrégats passent par une base Postgres de service.

Table `daily_hub_risk` : une ligne par jour UTC de décision (`in_crs_dep_ts_utc`), hub et `split`, avec `pairs` (toutes les paires), `labelled_pairs` (paires avec label), `missed_pairs` (correspondances ratées parmi les labellisées) et `missed_rate` = `missed_pairs / labelled_pairs`, vide si aucune paire n'a de label. Les graphiques additionnent tous les splits : filtrer sur `split` pour un taux par split.

```powershell
docker compose --profile superset up -d --build
python -m src.analytics.export_serving --gold data/sample-gold/ml_connection_features
python docker/superset/provision.py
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
- **Cube** : `--cube <dossier du cube>` charge `risk_cube` (voir plus bas). Essayé sur l'échantillon seulement.

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Aucun critère n'est validé tant que ces étapes n'ont pas été faites sur la Gold complète. La table complète du run Airflow de la recette #47 contient 91 714 847 paires.

L'export lit la Gold du run au format Delta avec Spark, à son dernier snapshot (la version est affichée), agrège par jour UTC, hub et split, puis ne transfère que les agrégats vers Postgres. La Gold n'est jamais chargée en mémoire dans pandas. Si `--gold` n'est pas une table Delta (échantillon Parquet), pandas est utilisé.

```powershell
$run = "data/airflow/runs/<hash>"   # remplacer <hash> par le dossier du run (voir docs/monitoring.md)
docker compose --profile superset up -d --build --wait
python -m src.analytics.export_serving --gold "$run/gold/ml_connection_features" --spark-memory 4g
python docker/superset/provision.py
```

`$run` est la racine du run Airflow, `data/airflow/runs/<hash>/` (voir `docs/monitoring.md`) ; la variable est à redéfinir dans chaque nouveau terminal PowerShell. Java et `requirements-ml.txt` sont nécessaires pour la lecture Delta.

Option séparée : le cube. `--cube` attend le dossier qui contient `risk_cube/`, soit `$run/gold/cube/<splits>` (`train` par défaut), écrit par `python -m src.analytics.cube`.

```powershell
python -m src.analytics.export_serving --gold "$run/gold/ml_connection_features" --cube "$run/gold/cube/train"
```

Résultats attendus :

- `daily_hub_risk` contient une ligne par jour UTC, hub et split du périmètre 2024. `SUM(pairs)` est égal au nombre de lignes de la Gold complète (91 714 847 pour la recette) et `SUM(labelled_pairs)` lui est inférieur ou égal.
- `SUM(missed_pairs) / SUM(labelled_pairs)` dans Postgres est égal au grand nombre du tableau, et au même calcul fait avec Spark sur le même snapshot Delta.
- Le graphique par jour et par aéroport affiche toutes les dates du périmètre, sans trou inexpliqué.

Essayé sur l'échantillon seulement : le chemin Delta (table Delta écrite à partir de l'échantillon, résultat identique à celui de pandas) et `--cube` avec un cube généré depuis l'échantillon. Leur usage sur la Gold complète est à valider chez Youssef : durée, mémoire du driver et chemin exact du cube.

Reste à vérifier après cette étape : les cinq critères listés plus haut et le temps de chargement du tableau sur la volumétrie complète.
