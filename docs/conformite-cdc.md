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