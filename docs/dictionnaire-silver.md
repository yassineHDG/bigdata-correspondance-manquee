# Dictionnaire des données Silver

Le build lit les tables Delta Bronze `flights` et `metar` ainsi que les
instantanés locaux du catalogue IEM et de la correspondance IATA/ICAO
NOAA utilisés par Bronze. Les sorties Delta sont sous `data/silver/`.
Le [contrat ML](contrat-donnees-ml.md) fixe les clés et le label.
La [définition](definition-correspondance.md) fixe les critères
d’admissibilité et l’ordre des règles du label.

## Vols (`data/silver/flights`)

Une ligne par vol conservé. Les rejets et doublons sont comptés
séparément.

| Champs | Type et origine |
| --- | --- |
| `flight_id` | Chaîne stable formée par la date BTS, le déclarant, le numéro de vol, l’origine, la destination et le départ prévu BTS. |
| `flight_date`, `reporting_airline`, `flight_number`, `origin`, `dest`, `distance_mi` | Date BTS, codes et numéro de vol déclarés et distance en miles. |
| `origin_tz`, `dest_tz`, `origin_station`, `dest_station` | Fuseaux IANA et stations issus du référentiel local à partir de l’aéroport et de l’État BTS. |
| `crs_dep_ts_utc`, `crs_arr_ts_utc`, `dep_ts_utc`, `arr_ts_utc` | Horaires prévus et réels en UTC. Les horaires réels non établis restent nuls. |
| Les champs correspondants `*_ts_local` | Heure civile à l’origine au départ et à la destination à l’arrivée. Les instants UTC associés distinguent les heures répétées. |
| `cancelled`, `diverted`, `arr_delay_min` | Statuts BTS typés et retard d’arrivée en minutes si une arrivée normale est établie. |
| `tail_number`, `prev_flight_id` | Identifiant d’avion normalisé et vol précédent observé dans le périmètre Bronze, ordonné par départ prévu UTC et identifiant de vol. La référence permet de retrouver les horaires du précédent dans la table. Les tronçons hors périmètre peuvent manquer. |
| `origin_metar`, `hub_metar` | Pour un vol entrant, dernier rapport de chaque station strictement avant le départ prévu du vol entrant (`T`). Chaque structure contient `observed_at_utc`, le texte METAR, le vent, la visibilité, les codes météo et la provenance. |
| `origin_hourly_metar`, `hub_hourly_metar` | Même structure, renseignée uniquement si le dernier rapport à la station est dans la même heure UTC que `T`. La valeur est nulle si le rapport est absent ou date d’une heure antérieure. |
| `source` | Provenance Bronze du vol. |

Les heures planifiées sont résolues avec la durée prévue BTS et les
fuseaux du référentiel, puis vérifiées contre l’heure d’arrivée locale
déclarée. Une date ou un horaire prévu irrésoluble est journalisé.
Les instants réels s’appuient sur les retards BTS et sont vérifiés
contre le HHMM réel. Pour un déroutement ayant rejoint sa destination,
l’arrivée au hub peut être établie par le retard BTS dédié. La cible
`in_arr_delay_min` reste nulle pour un vol dérouté.

La jointure météo ordonne les événements par station et instant UTC.
Une observation à `T` ou après est exclue des deux associations.
Le dernier rapport avant `T` reste disponible pour le contrat ML avec
l’ancienneté permise par ce contrat. L’association horaire ne retient
ce rapport que si son heure UTC est celle de `T`.

## Correspondances (`data/silver/connections`)

Une ligne par paire admissible.

| Champs | Type et origine |
| --- | --- |
| `connection_id`, `in_flight_id`, `out_flight_id`, `hub` | Identifiant formé à partir des identifiants des deux vols, clés de jointure et code du hub. |
| `in_crs_dep_ts_utc`, `in_crs_arr_ts_utc`, `out_crs_dep_ts_utc` | Horaires prévus du contrat, accompagnés des variantes locales. |
| `in_arr_ts_utc`, `out_dep_ts_utc` | Horaires réels utilisés pour le label, accompagnés des variantes locales. |
| `missed`, `unlabelled_reason` | Label binaire nullable. Motif nul si label présent, sinon `inbound_cancelled` ou `actual_time_missing`. |
| `in_arr_delay_min` | Retard réel d’arrivée de l’entrant. Cible de régression uniquement. |

## Contrôles et rejets

`rejected_flights` et `rejected_metar` conservent les lignes rejetées
et `quality_status`. Les doublons sont arbitrés de manière déterministe
et comptés. Les rapports `gx_flights.json` et `gx_metar.json`
enregistrent les résultats Great Expectations sur les critères
d’admission, rapprochés des comptes de lignes dans `report.json`.
Avant l’écriture des vols, Great Expectations vérifie que tous les
rapports associés précèdent `T` et que les associations horaires
sont dans la même heure UTC que `T`. `gx_metar_join.json` consigne
le résultat et la couverture. Une association invalide bloque
l’écriture. Les rapports absents restent nuls et sont comptés
séparément à l’origine et au hub pour chacune des deux associations.

Le taux de labels positifs se calcule sur les paires labellisées. Les
taux d’exclusion par motif se calculent sur toutes les paires
admissibles. Le taux de `Tail_Number` manquant utilise les lignes vols
Bronze du périmètre dont l’identifiant est vide ou nul après retrait
des espaces. Les taux météo utilisent les vols Silver entrants
distincts, séparément à l’origine et au hub.
