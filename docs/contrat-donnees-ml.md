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
| `missed` | int (0/1), nullable | Label de correspondance ratée (`docs/definition-correspondance.md` §3). `0` ou `1` pour une paire labellisée, null pour une paire candidate non labellisée |
| `unlabelled_reason` | string, nullable | Null si `missed` est renseigné. Sinon `inbound_cancelled` (vol entrant annulé) ou `actual_time_missing` (arrivée réelle de l'entrant ou départ réel du sortant non établi) |
| `in_arr_delay_min` | double | Retard réel à l'arrivée du vol entrant, null si annulé ou dérouté. Cible du GBTRegressor uniquement, jamais une feature |

Toutes les heures en UTC, avec l'heure locale conservée à côté (complication 4).

Les paires hors définition (escale prévue hors de 45 min à 4 h, ou changement de jour local au hub) ne figurent pas dans la table. Les paires non labellisées y restent, pour que Silver puisse compter les exclusions par motif. Le taux de `missed = 1` se calcule uniquement sur les paires où `missed` n'est pas null.

## Ce que B produit dans Gold

Table `gold.ml_connection_features`, une ligne par correspondance :

- les clés `connection_id`, `hub`, `in_crs_dep_ts_utc` ;
- uniquement les features de la liste blanche de `docs/features-autorisees.md` ;
- le label `missed` (GBTClassifier) et la cible `in_arr_delay_min` (GBTRegressor). Le GBTClassifier n'est entraîné et évalué que sur les lignes où `missed` n'est pas null ;
- la colonne `split` (`train`, `valid`, `test`).

Le calcul des features partagées (historiques sur 30 jours, rotation des avions) vivra dans `src/common/features.py`, importé par le batch et le streaming (complication 5). Ce module est à écrire avec A.

Partitionnement proposé : année, mois, hub (complication 6).

## Deux modèles

- **GBTClassifier** (imposé par le CDC §6) : probabilité que la correspondance soit ratée. Poids de classe dans le GBT, seuil choisi sur `valid` pour le meilleur rappel à précision fixée (`MIN_PRECISION` dans `src/ml/config.py`, à valider en équipe).
- **GBTRegressor** (complément, non imposé) : retard d'arrivée du vol entrant, mesuré en MAE et RMSE contre une baseline « retard moyen de l'entraînement ». Il utilise exactement les mêmes features autorisées.

## Découpage temporel

Le découpage se fait sur le mois de `in_crs_dep_ts_utc`. Le découpage aléatoire est interdit (CDC §6).

| Partie | Mois de 2024 | Usage |
| --- | --- | --- |
| `train` | janvier à septembre | Entraînement |
| `valid` | octobre | Choix des hyperparamètres et du seuil |
| `test` | novembre et décembre | Évaluation finale, une seule fois, seuil figé |

Le CDC demande un mois de validation entre l'entraînement et le test. Octobre est donc pris dans la période janvier-octobre.

Une correspondance appartient au mois de son instant de décision. Les historiques sur 30 jours de début novembre lisent la fin octobre, ce qui est autorisé car ces jours sont passés à l'instant `T`.

## Échantillons

- **Développement de B** : quelques jours d'un seul hub, lus depuis Silver dès que A l'a produit, pour itérer vite sur la machine de B.
- **Échantillon pour C** : `data/sample-gold/`, quelques milliers de lignes de `gold.ml_connection_features` et des agrégats, fourni par A et B en phase 2 (CDC §7).

## Réponses de A (3 décembre 2026)

| Question | Réponse de A | Statut |
| --- | --- | --- |
| Année et hubs | 2024 ; American, Delta, United ; 12 hubs : ATL, DFW, ORD, DEN, CLT, EWR, SFO, LAX, MIA, IAH, DTW, PHX. | Validé |
| MCT | 45 min pour les correspondances domestiques de la V1, selon la règle de projet donnée par A. | À confirmer dans la définition du label |
| Taux de labels positifs | À mesurer sur les correspondances labellisées dans Silver | À mesurer |
| Vols sans `Tail_Number` | À mesurer sur les vols du périmètre après lecture BTS | À mesurer |
| Vols sans METAR avant `T` | À mesurer après jointure METAR, séparément à l'origine et au hub | À mesurer |

## Points à vérifier en phase 1

1. **Compagnies régionales.** En V1, conserver le filtre `Reporting_Airline` sur `AA`, `DL` et `UA` adopté dans la PR #13. Les vols déclarés sous d'autres codes sont exclus, y compris les vols régionaux commercialisés par ces réseaux. Étudier ultérieurement la table Marketing Carrier On-Time Performance et son champ `Marketing_Airline_Network` pour mesurer le gain de couverture.
2. **Vols internationaux.** La table BTS Reporting Carrier On-Time Performance couvre les vols domestiques sans escale. Le seuil de 60 min pour les correspondances internationales est hors périmètre de la V1.
3. **METAR aux aéroports d'origine.** Les features `origin_wx_*` lisent la météo à l'origine du vol entrant, qui peut se trouver hors des 12 hubs. Le taux de vols sans METAR avant `T` doit donc être mesuré aussi aux origines, pas seulement aux hubs.
