# Références du lot 3 (sections 4 et 5)

La numérotation prolonge provisoirement celle du lot 2. Le lot 5 fusionnera les références communes. Les chemins relatifs désignent les sources du dépôt disponibles sur `main` au commit `ec6a824`.

| Réf. | Source | Usage dans le rapport |
| --- | --- | --- |
| R15 | [Features autorisées](../features-autorisees.md), [liste d’entrée du GBT](../../src/ml/feature_set.py) et [tests anti-fuite](../../tests/test_no_leakage.py) | T, variables, exclusions |
| R16 | [Définition de la correspondance](../definition-correspondance.md) et [conformité CDC, build Silver](../conformite-cdc.md#phase-2--build-silver-33-et-complications-1-et-4) | Label, 7,2557 % toutes périodes 2024 |
| R17 | [Interface des features](../interface-features.md) et [module commun](../../src/common/features.py) | Disponibilité des faits, METAR, rotation, historiques, calcul commun |
| R18 | [Entraînement GBT, MLflow et seuil](../entrainement-ml.md) | Volumes Gold, calendrier, modèle, calibration, seuil, baseline et consultations du test |
| R19 | [Manifeste de parité](../../config/parity.yaml), [test](../../tests/test_parity.py) et [résultat du rejeu #38](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/38) | T3, snapshots, fenêtre, résultat observé |
| R20 | [Publication des résultats du run gelé](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/30#issuecomment-7505068398), [seuil](../../config/thresholds.yaml) et [métriques de validation v1](../../config/model_validation_v1.json) | T4, identité du modèle et du run |
| R21 | [Compte rendu du scoring de validation #59](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/59) | T5, effectifs par niveau, métriques gelées et périmètre de lecture |
| R22 | [Décisions et panneaux Superset](../superset.md) et [recette du coût #61](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/61) | Matrice de validation, coût, source et population du panneau prédictif |
| R23 | [Recette Airflow #47](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/47#issuecomment-7653268771) | Provenance du run distinct `42883f64` et de son seuil 0,144 |
| R24 | [Démo de bout en bout](../demo-46.md) | Population de l’extrait opérateur et distinction avec Superset |
| R25 | [Importances globales versionnées](../../config/model_importance_v1.json) | F3, parts par famille du modèle v1 |
