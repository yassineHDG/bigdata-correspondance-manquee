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
