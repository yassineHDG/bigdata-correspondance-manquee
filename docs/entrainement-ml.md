# Entraînement GBT, MLflow et seuil (phase 3, partie B)

Ce document décrit l’entraînement du GBTClassifier sur Gold (CDC §6, complications 2 et 3, issue #30). Les commandes s’exécutent sur la machine qui héberge la Gold complète.

## Vérification de Gold avant l’entraînement

`src/ml/check_gold.py` lit la dernière version Delta de
`data/gold/ml_connection_features` et s’arrête en erreur si le schéma diffère
de `GOLD_CONNECTION_FEATURES_SCHEMA` (36 colonnes), si le total diffère de
91 714 847 lignes ou si un split diffère des comptes attendus (train
68 527 089, valid 8 464 164, test 14 723 594). La session Spark doit être en
UTC. Aucun instant de décision `T` (`in_crs_dep_ts_utc`) ne doit être nul,
chaque split ne doit contenir que ses mois UTC de `SPLIT_MONTHS` (train 1 à
9, valid 10, test 11 et 12), toutes les années de `T` doivent valoir 2024 et
les partitions `year`/`month` doivent égaler l’année et le mois UTC de `T`.
Il vérifie aussi que le split est temporel, que le label `missed` ne vaut que 0, 1 ou null, que toutes les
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
calculée en un seul passage. Si aucun seuil de la grille n’atteint 0,30, le
run s’arrête avant le test (`ThresholdNotReached`), avec l’étiquette
`threshold_found=false` et la meilleure précision atteinte
(`valid_best_precision`). Toute autre règle de seuil demande une décision
explicite de l’équipe. Le seuil est enregistré dans MLflow, avec l’étiquette
`threshold_frozen`, avant que la moindre ligne de test soit évaluée. Le test
est évalué une seule fois avec ce seuil.

## Consultations du test

Le run court de relecture du 7 décembre 2026 chez A (5 % du train, commit
`b839f6b`, 16 min 38 s, seuil 0,144 à 30,02 % de précision sur la
validation) a évalué le test complet : c’est la **première consultation du
test**. Ses métriques de test ne sont ni publiées ni utilisées pour régler
quoi que ce soit. Depuis, un run court (`--train-fraction` inférieur à 1) ne
mesure que l’entraînement et la validation : le test n’est jamais évalué
(`test_evaluated=false`). Le run complet est la **seconde et dernière
consultation**, la seule dont les métriques de test sont publiées. Tout run
complet supplémentaire est noté ici avec sa raison.

## Scoring de la validation (octobre 2024)

`python -B -m src.ml.scoring_batch --gold <run>/gold/ml_connection_features` score la
**validation seule** (octobre 2024, hors échantillon d'entraînement) avec le modèle v1 du
registre et le seuil gelé 0,143 de `config/thresholds.yaml`. Pas de ré-entraînement, registre
inchangé. Le job n'a pas d'option de split. La Gold étant partitionnée par `year` et `month`, il
filtre d'abord les partitions `year = 2024` et `month = 10`, puis l'horodatage UTC de
décision : Spark élague les partitions de novembre et décembre et n'ouvre jamais leurs
fichiers (test `test_test_partitions_are_pruned_and_never_opened`). Le test reste non scoré.

Le résultat est écrit dans `gold/connection_scores_valid`, seule destination acceptée
(jamais `gold/connection_scores`, que lisent les alertes, ni `gold/connection_alerts` :
aucune alerte ni message Kafka n'est produit). `--overwrite` ne remplace que cette table. Colonnes : `connection_id`,
`hub`, `in_crs_dep_ts_utc`, `raw_score`, `score`, `decision` (1 = score ≥ seuil), `level`,
`split`, `model_version`, `run_id`, `threshold`. Le label `missed` n'y est pas copié. Le job
affiche en JSON la version Delta de la Gold lue, les comptes par niveau avec le taux observé
de ratées sur les paires étiquetées, la précision et le rappel au seuil, et la durée.

Niveaux (`config/levels.yaml`, validés sur la validation d'octobre 2024) : élevé si
score ≥ 0,143 (le seuil gelé, vérifié au chargement), moyen de 0,07 inclus à 0,143 exclu,
faible en dessous. La borne 0,07 est une convention : aucune cassure n'existe autour de 0,07.

`python -m src.analytics.export_serving --scores <run>/gold/connection_scores_valid` charge
la table `daily_hub_levels` (`day`, `hub`, `split`, `scored_pairs`, `high_pairs`,
`medium_pairs`, `low_pairs`, `high_share`) à partir des scores seuls : la Gold n'est pas
relue, ni ses labels, ni le test. Elle ne contient que la validation et refuse toute autre
valeur de `split`. `daily_hub_risk` (`--gold`) reste inchangée.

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
durée, sans enregistrement dans le registre : la validation reste complète,
le test n’est pas évalué. Ensuite le run complet, enregistré dans le Model
Registry sous `correspondance-manquee-gbt`.

## Scoring après rechargement

Le modèle enregistré contient le prétraitement et le GBT. La correction des
cotes (`class_weight_positive`) et le seuil (`threshold`) sont des
paramètres du run. `src/ml/scoring.py` les relit depuis le run d’une version
du registre (`load_registered`) et applique la même fonction `score` qu’en
batch : probabilité du modèle, probabilité corrigée et décision. Un test
vérifie qu’un modèle rechargé depuis le registre reproduit exactement les
probabilités corrigées et les décisions du batch. Le scoring en flux devra
passer par ces deux fonctions.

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
