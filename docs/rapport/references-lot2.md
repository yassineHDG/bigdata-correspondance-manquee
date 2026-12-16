# Références du lot 2 (sections 1 à 3)

Numérotation provisoire : le lot 5 fusionne ces références avec celles des autres sections et renumérote. Les chemins du dépôt sont ceux de `main` au SHA `ec6a824` (PR #71 mergée). Une référence vers un commentaire de PR renvoie à l'exécution documentée, pas à une valeur recopiée.

| Réf. | Document | Section ou ancre | Utilisé pour |
| --- | --- | --- | --- |
| R1 | Cahier des charges v2 (`CAHIER_DES_CHARGES.pdf`) | §3 (architecture), §4 (périmètre), §5 (complications 1, 4, 5, 6, 7), §11.2 | exigences, complications, alternatives « même jour » |
| R2 | `docs/definition-correspondance.md` | §1 à §4 | périmètre, MCT, paire candidate, règles du label, cas limites |
| R3 | `docs/conformite-cdc.md` | phases 1 à 3 (volumes BTS 2024, couverture METAR, build Silver, Gold partie A) | volumes, rejets, taux Silver, couverture des statuts, Gold 91 714 847 |
| R4 | `README.md` | Architecture Lambda, Rejouer les départs, Scoring du rejeu, Alertes du rejeu, Parité, Reprise du rejeu, DAG Airflow | chemins batch et streaming, watermark, reprise, DAG |
| R5 | `config/perimeter.yaml` | fichier entier | année, compagnies, hubs |
| R6 | `docs/gouvernance.md` | §1 (données réelles utilisées), « Absence de données de disponibilité des sièges » | sources publiques, absence de données personnelles, alternatives sur deux jours |
| R7 | `docs/demo-46.md` | Relevé de la répétition (B, 15 décembre 2026) | chrono 739 s / 660 s, scoring de 510 s, exécution dans `vols-airflow` |
| R8 | `docs/monitoring.md` | Essai de recette sur la Gold complète (#49) | 1 041 alertes, offset 1 057, lot de 375 s |
| R9 | `docs/dictionnaire-silver.md` | Vols, Correspondances, Contrôles et rejets | colonnes Silver, jointure météo, rotation, dénominateurs des taux |
| R10 | `docs/entrainement-ml.md` (Vérification de Gold), `src/ml/check_gold.py`, `src/ml/config.py` | `SPLIT_MONTHS`, effectifs par split | splits et mois, schéma de 36 colonnes |
| R11 | Commentaire de B sur la PR #47 (`#issuecomment-7653268771`) | relevé de la recette complète | run `review_05a262f_full_youssef_20261210_185516`, durées, run MLflow `42883f64` |
| R12 | `src/orchestration/dags/vols_batch.py` | graphe du DAG | tâches et ordre |
| R13 | `src/common/features.py`, `docs/interface-features.md` | `compute_connection_features` | module partagé batch et streaming |
| R14 | `tests/test_label.py` | cas limites du label | dix cas du document de définition |
