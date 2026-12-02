# Contrat de données entre A (lakehouse) et B (ML)

Ce document dit ce que le ML de B attend des tables produites par A. Il doit être relu et validé par A avant que B écrive l'entraînement. Rien ici n'est encore produit : ce sont des attentes, pas des tables existantes.

## Ce que B attend de Silver

Une table des correspondances reconstruites, une ligne par couple (vol entrant, vol sortant), selon `docs/definition-correspondance.md` (complication 1, co-signée par A et B).

| Colonne | Type | Remarque |
| --- | --- | --- |
| `connection_id` | string | Identifiant stable de la correspondance |
| `in_flight_id`, `out_flight_id` | string | Identifiants des deux vols dans Silver |
| `hub` | string | Code IATA de l'aéroport de correspondance |
| `in_crs_dep_ts_utc` | timestamp | Départ prévu du vol entrant, sert d'instant de décision `T` |
| `in_crs_arr_ts_utc`, `out_crs_dep_ts_utc` | timestamp | Horaires prévus en UTC |
| `missed` | int (0/1) | Label de correspondance ratée |
| `in_arr_delay_min` | double | Retard réel à l'arrivée du vol entrant, null si annulé ou dérouté. Cible du GBTRegressor uniquement, jamais une feature |

Toutes les heures en UTC, avec l'heure locale conservée à côté (complication 4).

## Ce que B produit dans Gold

Table `gold.ml_connection_features`, une ligne par correspondance :

- les clés `connection_id`, `hub`, `in_crs_dep_ts_utc` ;
- uniquement les features de la liste blanche de `docs/features-autorisees.md` ;
- le label `missed` (GBTClassifier) et la cible `in_arr_delay_min` (GBTRegressor) ;
- la colonne `split` (`train`, `valid`, `test`).

Le calcul des features partagées (historiques sur 30 jours, rotation des avions) vivra dans `src/common/features.py`, importé par le batch et le streaming (complication 5). Ce module est à écrire avec A.

Partitionnement proposé : année, mois, hub (complication 6).

## Deux modèles

- **GBTClassifier** (imposé par le CDC §6) : probabilité que la correspondance soit ratée. Poids de classe dans le GBT, seuil choisi sur `valid` pour le meilleur rappel à précision fixée (`MIN_PRECISION` dans `src/ml/config.py`, à valider en équipe).
- **GBTRegressor** (complément, non imposé) : retard d'arrivée du vol entrant, mesuré en MAE et RMSE contre une baseline « retard moyen de l'entraînement ». Il utilise exactement les mêmes features autorisées.

## Découpage temporel

Le découpage se fait sur le mois de `in_crs_dep_ts_utc`. Le découpage aléatoire est interdit (CDC §6).

| Partie | Mois (année du périmètre, 2024 proposé) | Usage |
| --- | --- | --- |
| `train` | janvier à septembre | Entraînement |
| `valid` | octobre | Choix des hyperparamètres et du seuil |
| `test` | novembre et décembre | Évaluation finale, une seule fois, seuil figé |

Le CDC demande un mois de validation entre l'entraînement et le test. Octobre est donc pris dans la période janvier-octobre.

Une correspondance appartient au mois de son instant de décision. Les historiques sur 30 jours de début novembre lisent la fin octobre, ce qui est autorisé car ces jours sont passés à l'instant `T`.

## Échantillons

- **Développement de B** : quelques jours d'un seul hub, lus depuis Silver dès que A l'a produit, pour itérer vite sur la machine de B.
- **Échantillon pour C** : `data/sample-gold/`, quelques milliers de lignes de `gold.ml_connection_features` et des agrégats, fourni par A et B en phase 2 (CDC §7).

## Questions pour A

1. Quelle année et quels hubs dans `config/perimeter.yaml` ? Le tableau ci-dessus suppose 2024.
2. Quel MCT par hub, et d'où vient-il ?
3. Le taux de labels positifs mesuré dans Silver (sortie attendue de la phase 2).
4. Le taux de vols sans `Tail_Number` exploitable, qui empêche de reconstruire la rotation.
5. Le taux de vols sans observation METAR avant `T`.
