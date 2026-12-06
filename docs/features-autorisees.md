# Features autorisées et interdites (complication 2)

Ce document est la source unique de la liste blanche et de la liste noire des colonnes du modèle. Le test `tests/test_no_leakage.py` lit directement les deux tableaux ci-dessous. Une feature qui n'est pas dans la liste blanche fait échouer le test. Toute nouvelle feature doit donc être ajoutée ici dans la même PR que le code.

## Instant de décision

Par défaut, l'instant de décision `T` est l'**heure de départ prévue du vol entrant**, en UTC (CDC §5, complication 2). Une information n'est autorisée que si elle est connue strictement avant `T`.

Les noms ci-dessous sont ceux de la table Gold de features (`gold.ml_connection_features`, voir `docs/contrat-donnees-ml.md`). Les noms des colonnes sources US DOT / BTS sont indiqués pour faire le lien avec Silver. Ils seront alignés sur le schéma Silver de A dès qu'il existera.

## Liste blanche

| Feature | Source | Disponible à partir de |
| --- | --- | --- |
| `sched_layover_min` | Départ prévu du vol sortant moins arrivée prévue du vol entrant (`CRSDepTime`, `CRSArrTime`) | Publication des horaires |
| `mct_min` | Temps minimum de correspondance du hub (référentiel aéroports) | Référentiel |
| `layover_margin_min` | `sched_layover_min - mct_min` | Publication des horaires |
| `in_crs_dep_hour_local` | Heure locale de départ prévue du vol entrant | Publication des horaires |
| `in_crs_arr_hour_local` | Heure locale d'arrivée prévue du vol entrant | Publication des horaires |
| `out_crs_dep_hour_local` | Heure locale de départ prévue du vol sortant | Publication des horaires |
| `day_of_week` | Jour de la semaine de la correspondance | Publication des horaires |
| `in_carrier` | Compagnie du vol entrant (`Reporting_Airline`) | Publication des horaires |
| `out_carrier` | Compagnie du vol sortant (`Reporting_Airline`) | Publication des horaires |
| `same_carrier` | 1 si les deux vols ont la même compagnie | Publication des horaires |
| `hub` | Aéroport de correspondance | Publication des horaires |
| `in_origin` | Origine du vol entrant (`Origin`) | Publication des horaires |
| `out_dest` | Destination du vol sortant (`Dest`) | Publication des horaires |
| `in_distance` | Distance du vol entrant (`Distance`) | Publication des horaires |
| `out_distance` | Distance du vol sortant (`Distance`) | Publication des horaires |
| `prev_leg_arrived` | 1 si le vol précédent du même avion (`Tail_Number`) est arrivé avant `T` | Arrivée réelle du vol précédent, si avant `T` |
| `prev_leg_arr_delay_min` | Retard d'arrivée du vol précédent du même avion, null si `prev_leg_arrived = 0` | Arrivée réelle du vol précédent, si avant `T` |
| `sched_turnaround_min` | Départ prévu du vol entrant moins arrivée prévue du vol précédent du même avion | Publication des horaires |
| `route_arr_delay_mean_30d` | Retard moyen à l'arrivée de la route du vol entrant, sur les 30 jours avant le jour de `T` | Arrivée réelle connue strictement avant `T` |
| `hub_hour_dep_delay_rate_30d` | Part des départs en retard au hub pour la même heure locale prévue que le vol sortant, sur les 30 jours avant le jour de `T`. Un départ est en retard si départ réel − départ prévu ≥ 15 min (`DepDel15`) | Départ réel connu strictement avant `T` |
| `route_cancel_rate_30d` | Taux d'annulation de la route du vol sortant, sur les 30 jours avant le jour de `T`, parmi les statuts connus | Statut daté à `crs_arr_ts_utc + 24 h` (règle V1), strictement avant `T` |
| `origin_wx_wind_kt` | Vent METAR à l'origine du vol entrant, dernière observation avant `T` | Observation METAR avant `T` |
| `origin_wx_visibility_mi` | Visibilité METAR à l'origine, dernière observation avant `T` | Observation METAR avant `T` |
| `origin_wx_thunder` | 1 si un groupe de temps présent du METAR contient `TS` (`-TSRA`, `TSRA`, `+TSRA`, `VCTS`…) à l'origine, 0 si le METAR n'en contient pas, null si le rapport est inutilisable | Observation METAR avant `T` |
| `hub_wx_wind_kt` | Vent METAR au hub, dernière observation avant `T` | Observation METAR avant `T` |
| `hub_wx_visibility_mi` | Visibilité METAR au hub, dernière observation avant `T` | Observation METAR avant `T` |
| `hub_wx_thunder` | Même règle que `origin_wx_thunder`, au hub | Observation METAR avant `T` |
| `origin_wx_age_min` | `T` moins l'heure du dernier rapport METAR à l'origine, en minutes, conservé même au-delà du seuil d'ancienneté | Observation METAR avant `T` |
| `hub_wx_age_min` | Même calcul au hub | Observation METAR avant `T` |

Les historiques sur 30 jours portent sur les 30 dates civiles complètes avant la date de `T`, dans le fuseau de l'aéroport de départ des vols historiques (origine du vol entrant pour sa route, hub pour les départs et la route du vol sortant). Seuls les faits disponibles strictement avant `T` comptent. Vent, visibilité et orage sont nuls si le dernier rapport avant `T` est plus ancien que le seuil d'ancienneté `max_metar_age_min`, fixé à **90 min** après mesure sur Silver 2024 : les rapports METAR sont horaires, 90 min tolère un rapport manquant et n'écarte que 0,12 % des rapports à l'origine et 0,048 % au hub (détail dans `docs/interface-features.md`). La rotation repose sur l'affectation finale de l'avion publiée par BTS, acceptée comme connue à `T` en V1 (limite documentée dans `docs/interface-features.md`).

## Liste noire

| Colonne | Raison |
| --- | --- |
| `in_arr_delay_min` | Retard réel à l'arrivée du vol entrant (`ArrDelay`), connu après `T` |
| `in_arr_time` | Heure réelle d'arrivée du vol entrant (`ArrTime`) |
| `in_wheels_on` | Atterrissage réel du vol entrant (`WheelsOn`) |
| `in_taxi_in_min` | Roulage à l'arrivée (`TaxiIn`) |
| `in_air_time_min` | Temps de vol réel (`AirTime`) |
| `in_actual_elapsed_min` | Durée réelle du vol (`ActualElapsedTime`) |
| `in_dep_delay_min` | Retard réel au départ du vol entrant (`DepDelay`). Il n'est connu qu'au départ réel, donc après `T` avec l'instant de décision par défaut (voir question ouverte) |
| `in_dep_time` | Heure réelle de départ du vol entrant (`DepTime`) |
| `in_wheels_off` | Décollage réel du vol entrant (`WheelsOff`) |
| `in_taxi_out_min` | Roulage au départ (`TaxiOut`) |
| `in_cancelled` | Annulation du vol entrant (`Cancelled`), issue du vol |
| `in_diverted` | Déroutement du vol entrant (`Diverted`), issue du vol |
| `out_dep_delay_min` | Retard du vol sortant (`DepDelay`), interdit par le CDC |
| `out_dep_time` | Heure réelle de départ du vol sortant (`DepTime`) |
| `out_cancelled` | Annulation du vol sortant (`Cancelled`), sert au label |
| `out_diverted` | Déroutement du vol sortant (`Diverted`) |
| `carrier_delay_min` | Cause de retard (`CarrierDelay`), déclarée après l'arrivée |
| `weather_delay_min` | Cause de retard (`WeatherDelay`), déclarée après l'arrivée |
| `nas_delay_min` | Cause de retard (`NASDelay`), déclarée après l'arrivée |
| `security_delay_min` | Cause de retard (`SecurityDelay`), déclarée après l'arrivée |
| `late_aircraft_delay_min` | Cause de retard (`LateAircraftDelay`), déclarée après l'arrivée |
| `actual_layover_min` | Escale réelle, dérivée de l'issue de la correspondance |
| `missed` | Label lui-même |
| `unlabelled_reason` | Motif d'absence de label, dérivé des annulations et des horaires réels |
| `split` | Colonne technique du découpage temporel |

## Question ouverte à trancher en équipe

Le CDC autorise le « retard déjà constaté au départ ». Avec l'instant de décision par défaut (départ prévu), ce retard n'est pas encore connu. Deux options :

1. Garder `T` = départ prévu et laisser `in_dep_delay_min` en liste noire (choix actuel, le plus prudent).
2. Déplacer `T` au départ réel du vol entrant (`WheelsOff`). Le retard au départ devient alors autorisé, mais l'alerte arrive plus tard.

Tant que l'équipe n'a pas choisi l'option 2, `in_dep_delay_min` reste interdit.
