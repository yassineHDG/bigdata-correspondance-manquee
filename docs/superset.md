# Dashboard métier Superset (phase 5, lot 2)

Échafaudage validé sur l'échantillon Gold de 5 000 lignes. Il doit être revalidé sur la Gold complète avant d'être déclaré terminé.

Superset ne lit pas Delta. Seuls des agrégats passent par une base Postgres de service.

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
- **Cube** : `--cube` charge `risk_cube` pour la Gold complète, non essayé.

## Revalidation sur la Gold complète (à lancer là où elle se trouve)

Aucun critère n'est validé tant que ces étapes n'ont pas été faites sur la Gold complète. La table complète contient 91 714 847 paires (run Airflow de la recette #47).

```powershell
docker compose --profile superset up -d --build --wait
python -m src.analytics.export_serving --gold data/gold/ml_connection_features --cube
python docker/superset/provision.py
```

Résultats attendus :

- `daily_hub_risk` contient une ligne par jour et par aéroport sur le périmètre UTC 2024, et `SUM(labelled_pairs)` est inférieur ou égal à 91 714 847 (les paires sans label sont exclues).
- `SUM(missed_pairs) / SUM(labelled_pairs)` dans Postgres est égal au grand nombre du tableau. Le contrôle croisé se fait avec le même calcul sur la Gold par Spark.
- Le graphique par jour et par aéroport affiche toutes les dates du périmètre, sans trou inexpliqué.
- Le chemin exact de la Gold complète est à confirmer chez le détenteur de la table : `data/gold/ml_connection_features` est le nom supposé d'après l'échantillon.

Reste à vérifier après cette étape : les cinq critères listés plus haut, le temps de chargement du tableau sur la volumétrie complète et `--cube`.
