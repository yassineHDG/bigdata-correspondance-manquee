# Suivi de conformité au cahier des charges

Les chemins ci-dessous désignent les emplacements prévus. Renseigner les preuves et liens de PR au fil des phases.

| Exigence du §2 | Emplacement prévu | Preuve attendue |
| --- | --- | --- |
| Ingestion en flux | `src/ingestion/` | Topic Kafka et messages consommés pendant le rejeu |
| Lakehouse et qualité | `src/lakehouse/`, `src/lakehouse/quality/` | Tables Delta interrogeables et rapport Great Expectations |
| Analytics | `src/analytics/cube_queries.sql` | Requêtes Spark SQL sur Gold |
| Machine learning | `src/ml/`, `src/common/` | Pipeline GBT, découpage temporel, métriques et baseline |
| MLOps | `src/orchestration/dags/`, MLflow | DAG visible et runs comparables |
| Restitution | Superset, Grafana, `api/`, `frontend/` | Trois restitutions démontrables en direct |
| Gouvernance | `docs/`, rapport technique | Dictionnaire de données, sécurité et chapitre RGPD |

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
