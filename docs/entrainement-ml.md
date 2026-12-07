# Entraînement GBT, MLflow et seuil (phase 3, partie B)

Ce document décrit l’entraînement du GBTClassifier sur Gold (CDC §6, complications 2 et 3, issue #30). Les commandes s’exécutent sur la machine qui héberge la Gold complète.

## Vérification de Gold avant l’entraînement

`src/ml/check_gold.py` lit la dernière version Delta de
`data/gold/ml_connection_features` et s’arrête en erreur si le schéma diffère
de `GOLD_CONNECTION_FEATURES_SCHEMA` (36 colonnes), si le total diffère de
91 714 847 lignes ou si un split diffère des comptes attendus (train
68 527 089, valid 8 464 164, test 14 723 594). Il vérifie aussi que le split
est temporel, que le label `missed` ne vaut que 0, 1 ou null, que toutes les
features de `src/ml/feature_set.py` existent dans Gold et qu’elles sont sur la
liste blanche. Il rapporte, par split, les paires labellisées et le taux de
`missed`.

```bash
python -B -m src.ml.check_gold --data-dir data --spark-memory 2g
```

## Pipeline et anti-fuite

`src/ml/train.py` lit la même version Delta et ne garde que les colonnes de
`src/ml/feature_set.py`, contrôlées contre la liste blanche de
`docs/features-autorisees.md` avant toute lecture. Le split vient de la
colonne `split` de Gold, jamais d’un tirage aléatoire. Les paires sans label
sont exclues de l’entraînement et des métriques.

Le pipeline Spark MLlib enchaîne `StringIndexer` (`handleInvalid=keep`),
`Imputer` (médiane), `VectorAssembler` et `GBTClassifier`. `maxBins` est
calculé sur le train pour couvrir toutes les catégories plus une. Les
positifs du train sont pondérés par le rapport négatifs sur positifs.

## Probabilité calibrée

La pondération multiplie les cotes de la classe positive par le poids `w`.
La probabilité affichée divise ces cotes par `w` :
`p = q / (q + w × (1 − q))`, où `q` est la probabilité du modèle. Le poids
est enregistré dans MLflow (`class_weight_positive`) pour que le scoring en
flux applique la même correction. La calibration est contrôlée sur la
validation par un tableau de fiabilité en 10 classes, le score de Brier et
l’ECE (`valid_reliability.json`).

## Seuil figé avant le test

Le seuil est choisi sur la validation seulement : rappel maximal avec une
précision d’au moins 0,30 (`MIN_PRECISION`), sur une grille de 1 000 seuils
calculée en un seul passage. Si aucun seuil n’atteint 0,30, le run prend le
seuil de F1 maximal et l’indique dans `threshold_rule`. Le seuil est
enregistré dans MLflow, avec l’étiquette `threshold_frozen`, avant que la
moindre ligne de test soit évaluée. Le test est évalué une seule fois avec
ce seuil.

## Suivi MLflow

Chaque run enregistre les paramètres GBT, le périmètre
(`config/perimeter.yaml`, MCT, seuil METAR), le hash du commit, le chemin et
la version Delta de Gold, les comptes par split, le poids de classe, la
fraction d’entraînement, le seuil et sa règle. Les métriques couvrent la
validation et le test : PR-AUC, précision, rappel, F1, matrice de confusion
et accuracy, à côté de la baseline « toujours négatif » (accuracy, rappel
nul, PR-AUC égale au taux de positifs). Les durées d’entraînement et
d’évaluation sont journalisées. Sans `MLFLOW_TRACKING_URI`, le suivi utilise
`sqlite:///mlflow.db`, qui héberge aussi le Model Registry.

D’abord un run court sur une fraction stratifiée du train, pour mesurer la
durée, sans enregistrement dans le registre. La validation et le test
restent complets. Ensuite le run complet, enregistré dans le Model Registry
sous `correspondance-manquee-gbt`.

```bash
export MLFLOW_TRACKING_URI=sqlite:///mlflow.db
time python -B -m src.ml.train --data-dir data --spark-memory 4g --train-fraction 0.05
time python -B -m src.ml.train --data-dir data --spark-memory 4g --register
python -B -m src.ml.show_runs --last 2
```

`--register` exige le train complet. Le GBTRegressor et la comparaison avec
un Random Forest ne font pas partie de ce lot : `src.ml.train` n’entraîne que
le classifieur. `src/ml/show_runs.py` imprime les
paramètres, les métriques et les versions du registre à coller dans la PR.
Les métriques citées dans le rapport viennent uniquement de ces runs.
