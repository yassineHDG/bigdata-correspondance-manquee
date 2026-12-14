# API de lecture (#44)

Lecture seule sur les tables Gold d'un run. Elle ne charge ni le modèle ni Spark et ne re-score rien (CDC §10.1).

```sh
pip install -r requirements-api.txt   # tests: requirements-api-dev.txt
VOLS_API_DATA_DIR=<dossier> python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

`VOLS_API_DATA_DIR` (défaut `data/api`) contient, au format Delta ou Parquet :
`connection_scores` (obligatoire), `connection_features` (facultatif, `connection_id` + colonnes du contrat Gold) et `connection_alerts` (facultatif, signalé par `/meta`).
Sans `connection_features`, l'origine, la destination, les compagnies et la marge valent `null` (« donnée indisponible »).
`silver_connections` et `silver_flights` (facultatifs) ajoutent les vols entrant et sortant (compagnie, numéro, aéroports, horaires prévus) ; absents, `in_flight` et `out_flight` valent `null`.

| Endpoint | Rôle |
| --- | --- |
| `GET /api/v1/meta` | run, version du modèle, seuil 0,143, borne moyen 0,07, tables présentes, bornes des instants de décision, cohérence run/seuil |
| `GET /api/v1/hubs`, `GET /api/v1/hubs/{hub}` | par aéroport et pour la journée de `as_of` : correspondances évaluées, nombre par niveau, part estimée en risque élevé, alertes, moyennes à 30 jours connues à l'instant de décision (`null` si absentes) |
| `GET /api/v1/connections/{id}` | détail : vols, niveau, valeurs à l'instant de décision (liste blanche, jamais de label) |
| `GET /api/v1/connections/{id}/alternatives` | vols postérieurs sur la même route depuis `silver_alternatives`, triés par départ, `limit` (défaut 7, max 50), `offset` ; `availability_verified` vaut toujours `false` |
| `GET /api/v1/model/importance` | importance globale du modèle par famille, lue dans `config/model_importance_v1.json` (n'explique pas une prédiction) |
| `GET /api/v1/connections` | triées par score décroissant puis `connection_id`. Filtres `hub`, `level` (`high`, `medium`, `low`), `as_of` (horloge de rejeu, UTC, défaut : dernier instant de décision), `limit` (défaut 50, max 200), `cursor` (pagination par curseur) |

Niveaux : `high` si score ≥ 0,143, `medium` de 0,07 inclus à 0,143 exclu, `low` en dessous (bornes validées par B). Aucune colonne de label (`missed`, `in_arr_delay_min`) ni `raw_score` n'est servie. Toute méthode autre que GET renvoie 405.

Limite connue : le tri se fait en mémoire sur les lignes filtrées par `as_of`, `hub` et `level`. À re-mesurer sur la Gold complète avant la démo.
