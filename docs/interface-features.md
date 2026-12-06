# Interface commune des features Gold

Proposition A+B à valider par Youssef dans le [lot #24][issue]. Le CDC
§3.4 et la complication 5 imposent un seul calcul par feature et un même
schéma Gold versionné pour le batch et le streaming. Les deux chemins
importent `src/common/features.py` et `src/common/schemas.py` (§11.1).
Ce lot de phase 3 définit leur interface (§11.2). [CDC v2][cdc]

## Fonction publique et entrées

```python
compute_connection_features(
    connections: DataFrame,
    flights: DataFrame,
    history_facts: DataFrame,
    *,
    max_metar_age_min: float,
) -> DataFrame
```

- `connections` contient les paires déjà admises par Silver, ou leur projection
  équivalente en streaming. Colonnes requises : `connection_id`, `in_flight_id`,
  `out_flight_id`, `hub`, `in_crs_dep_ts_utc`, `in_crs_arr_ts_utc`,
  `out_crs_dep_ts_utc`, `in_crs_dep_ts_local`, `in_crs_arr_ts_local`,
  `out_crs_dep_ts_local`. `T` est `in_crs_dep_ts_utc`. Le calcul des features
  ne reçoit ni le label, ni la cible de régression, ni le motif d’exclusion.
- `flights` projette les vols Silver indexés par `flight_id`. Il fournit
  `origin`, `dest`, `reporting_airline`, `distance_mi`, `origin_tz`, les départs
  prévus `crs_dep_ts_utc` et `crs_dep_ts_local`, `crs_arr_ts_utc`, `arr_ts_utc`,
  `arr_delay_min`, `prev_flight_id`, `origin_metar` et `hub_metar`. La jointure
  sur les clés de la paire donne `I` (entrant) et `O` (sortant). Le vol `P`
  (tronçon précédent) est recherché par `I.prev_flight_id`. Seul un rattachement
  avion/tronçon établi avant `T` doit être utilisable. L’historique des
  affectations est à vérifier avec B avant le lot d’implémentation, sa date de
  disponibilité n’étant pas exposée par Silver.
- `history_facts` apporte l’état historique disponible. L’interface proposée
  attend `flight_id` (`string`), `fact` (`string`), `value` (`double`, nullable),
  `actual_at_utc` (`timestamp`, nullable) et `available_at_utc` (`timestamp`).
  Les faits sont `arrival_delay` (valeur `arr_delay_min`), `departure`
  (instant réel `dep_ts_utc` dans `actual_at_utc`) et `cancellation_status`
  (valeur `0`/`1` connue). Un fait ne peut être disponible avant son événement.
  Une seule version est admise par `(flight_id, fact)` : une version en
  double arrête le calcul au lieu d’être départagée. Un fait ne compte que
  s’il est disponible strictement avant `T`. Les vols historiques sont retrouvés par
  `flight_id` dans `flights`, sans répliquer une observation par paire.
- `max_metar_age_min` est le seuil commun aux deux chemins. B l’a fixé à
  **90 min** (`MAX_METAR_AGE_MIN`), après mesure de la distribution d’âge sur
  Silver 2024. L’API le demande explicitement.
  Elle renvoie `CONNECTION_FEATURES_SCHEMA`, une ligne par `connection_id`.
  Les adaptateurs fournissent les entrées et les instants de disponibilité.
  Toutes les formules appartiennent à la fonction commune.

`history_facts` est une entrée d’interface proposée. Silver fournit
`arr_delay_min` avec `arr_ts_utc` et permet de calculer le retard de départ à
partir de `dep_ts_utc` et de `crs_dep_ts_utc`. Il fournit `cancelled`, sans dater
la connaissance de l’annulation. Le lot suivant doit établir une source ou une
règle de disponibilité vérifiable avant d’exploiter ce statut en historique.
Une valeur BTS finale sans preuve de disponibilité reste inconnue à `T`.
Mesurer la couverture des faits avant de publier le taux d’annulation.
[Contrat ML][contract], [dictionnaire Silver][silver], [liste blanche][allow].

## Catalogue des sorties

Toutes les durées sont des écarts d’instants UTC exprimés en minutes. Les
heures locales proviennent des champs Silver, sans décalage codé en dur.
Pour les historiques, la convention proposée pour la revue est de prendre
les 30 dates civiles complètes précédant la date de `T` dans le fuseau de
l’aéroport de référence : origine de `I` pour sa route, hub pour les départs
du hub et pour la route de `O`. Utiliser la date locale du départ **prévu**
du vol historique dans ce fuseau. Filtrer en plus les faits sur
`available_at_utc < T`. Compter chaque vol une seule fois par agrégat.
Un agrégat sans observation admissible est nul, y compris au début du périmètre.
[Liste blanche][allow], [contrat ML][contract].

| Colonne Gold | Entrées Silver ou faits | Définition commune |
| --- | --- | --- |
| `sched_layover_min` | Paire `.out_crs_dep_ts_utc`, `.in_crs_arr_ts_utc` | Départ prévu de `O` moins arrivée prévue de `I`. |
| `mct_min` | `hub` et règle V1 de la définition du label | MCT domestique de 45 min pour le périmètre V1. |
| `layover_margin_min` | Les deux sorties précédentes | `sched_layover_min − mct_min`. |
| `in_crs_dep_hour_local` | Paire `.in_crs_dep_ts_local` | Heure du départ prévu de `I`, à son origine (0 à 23). |
| `in_crs_arr_hour_local` | Paire `.in_crs_arr_ts_local` | Heure de l’arrivée prévue de `I` au hub (0 à 23). |
| `out_crs_dep_hour_local` | Paire `.out_crs_dep_ts_local` | Heure du départ prévu de `O` au hub (0 à 23). |
| `day_of_week` | Paire `.in_crs_arr_ts_local` | Jour civil prévu de la correspondance au hub. Encodage ISO proposé (lundi 1 à dimanche 7). |
| `in_carrier` | `I.reporting_airline` | Code de la compagnie déclarante de `I`. |
| `out_carrier` | `O.reporting_airline` | Code de la compagnie déclarante de `O`. |
| `same_carrier` | `I.reporting_airline`, `O.reporting_airline` | `1` si les codes sont égaux, `0` sinon. |
| `hub` | Paire `.hub` | Code IATA du hub. Également clé et partition Gold. |
| `in_origin` | `I.origin` | Code IATA de l’origine de `I`. |
| `out_dest` | `O.dest` | Code IATA de la destination de `O`. |
| `in_distance` | `I.distance_mi` | Distance de `I` en miles, nulle si absente. |
| `out_distance` | `O.distance_mi` | Distance de `O` en miles, nulle si absente. |
| `prev_leg_arrived` | `I.prev_flight_id`, `P.arr_ts_utc`, `T` | `1` si la rotation est établie et l’arrivée réelle de `P` est connue strictement avant `T`, `0` sinon. |
| `prev_leg_arr_delay_min` | `P.arr_delay_min`, `prev_leg_arrived` | Retard réel de `P` si `prev_leg_arrived = 1`. Nul si le retard est absent ou la condition échoue. |
| `sched_turnaround_min` | `T`, `P.crs_arr_ts_utc` | `T` moins l’arrivée prévue de `P` si le précédent est connu, nul sinon. |
| `route_arr_delay_mean_30d` | Route orientée `(I.origin, I.dest)`, `arr_delay_min`, `arr_ts_utc` et fait `arrival_delay` | Somme des retards d’arrivée renseignés et connus, divisée par leur nombre sur cette route dans la fenêtre. |
| `hub_hour_dep_delay_rate_30d` | `hub`, `O.crs_dep_ts_local`, départs historiques `.origin`, `.crs_dep_ts_local`, `.crs_dep_ts_utc` et fait `departure` | Parmi les départs réels connus au hub à la même heure locale **prévue** que `O`, nombre de départs en retard divisé par leur nombre. Un départ est en retard si départ réel moins départ prévu est d’au moins 15 min (`DepDel15`). |
| `route_cancel_rate_30d` | Route orientée `(O.origin, O.dest)`, `cancelled` et fait daté `cancellation_status` | Nombre de statuts `1` divisé par le nombre de vols de la route dont le statut est connu dans la fenêtre. Les statuts inconnus restent hors dénominateur. |
| `origin_wx_wind_kt` | `I.origin_metar.sknt` | Vitesse numérique du vent en nœuds, si le rapport est utilisable. |
| `origin_wx_visibility_mi` | `I.origin_metar.vsby` | Visibilité numérique en miles, si le rapport est utilisable. |
| `origin_wx_thunder` | `I.origin_metar.metar` | Groupes de temps présent du texte METAR avant `RMK` : `1` si un groupe contient `TS` (`-TSRA`, `TSRA`, `+TSRA`, `VCTS` inclus), `0` si le rapport est lisible sans `TS`, nul si le rapport manque, est `NIL` ou illisible. `wxcodes` n’est pas utilisé, car IEM y écrit `M` aussi pour l’absence de phénomène. |
| `origin_wx_age_min` | `I.origin_metar.observed_at_utc`, `T` | `(T − observed_at_utc)` en minutes si le rapport précède `T`, nul sinon. |
| `hub_wx_wind_kt` | `I.hub_metar.sknt` | Même conversion du vent, appliquée au rapport du hub. |
| `hub_wx_visibility_mi` | `I.hub_metar.vsby` | Même conversion de la visibilité, appliquée au rapport du hub. |
| `hub_wx_thunder` | `I.hub_metar.metar` | Même lecture des groupes avant `RMK`, appliquée au rapport du hub. |
| `hub_wx_age_min` | `I.hub_metar.observed_at_utc`, `T` | Même calcul d’âge, appliqué au rapport du hub. |

Les champs météo utilisent le dernier rapport strictement avant `T`, à
l’origine de `I` et au hub. Au-delà du seuil, vent, visibilité et orage sont
nuls. À la borne, le rapport reste utilisable. Conserver l’âge d’un rapport
trop ancien pour mesurer l’ancienneté et distinguer ce cas d’un rapport absent.
Vérifier avec B le codage des phénomènes et des valeurs manquantes avant
l’implémentation. Les deux colonnes d’âge sont proposées par B en plus des
27 features de la liste blanche. Leur activation dans le modèle exige de
mettre à jour la liste blanche et ses contrôles dans le lot d’implémentation.
La congestion citée au CDC §3.4 reste soumise à la même règle de calcul partagé
pour les agrégats. La liste blanche actuelle ne définit pas de feature de
congestion ni sa formule. [Liste blanche][allow], [revue de B][review], [CDC v2][cdc].

## Mise en œuvre de B (lot #26)

`src/common/features.py` applique les décisions de la [revue de B][review25].
La signature et `CONNECTION_FEATURES_SCHEMA` restent ceux du lot #25.

- **Point-in-time.** `T = in_crs_dep_ts_utc`. La session Spark doit être en
  UTC, sinon la fonction s’arrête. `prev_leg_arrived` vaut `1` seulement si
  l’arrivée réelle de `P` est strictement antérieure à `T`.
- **Historiques sur 30 jours.** Un fait compte si son vol est prévu sur l’une
  des 30 dates civiles avant la date `D` de `T` et s’il est disponible
  strictement avant `T`. Le calcul additionne la somme glissante sur 30 jours,
  retire les faits devenus disponibles le jour `D` ou après, puis ajoute ceux
  du jour `D` antérieurs à `T`. Chaque terme est exact, sans jointure par plage
  pour chacune des paires. Le test `test_history_matches_a_naive_reference`
  compare ce calcul à un comptage direct sur 300 vols aléatoires.
- **Versions des faits.** `history_facts` doit contenir une seule version par
  vol et par type de fait. Une version en double arrête le calcul, au lieu
  d’être départagée silencieusement.
- **Départ en retard.** Départ réel moins départ prévu d’au moins 15 min
  (`DepDel15`).
- **Annulations.** La fonction lit `available_at_utc` tel que l’adaptateur le
  fournit (`crs_arr_ts_utc + 24 h` en V1). Les statuts inconnus restent hors du
  dénominateur. Les couvertures publiées par A (111 443 / 115 572,
  112 309 / 116 385 et 116 364 / 119 783) donnent bien 96,43 %, 96,50 % et
  97,15 %.
- **Orage.** IEM écrit `M` dans `wxcodes` aussi bien pour une valeur manquante
  que pour l’absence de phénomène. La fonction lit donc les groupes de temps
  présent du texte METAR, avant `RMK`. Elle renvoie `1` si un groupe contient
  `TS` (`-TSRA`, `TSRA`, `+TSRA`, `VCTS`…), `0` si le texte est lisible sans
  `TS`, et null si le texte manque, s’il s’agit d’un rapport `NIL` ou si le
  corps est illisible (sans en-tête station et heure, ou sans groupe de vent).
  A a confirmé sur Bronze ATL que `wxcodes` vaut `M` pour un rapport sans
  phénomène (relecture de la #28).
- **Vent et visibilité.** Une valeur numérique est convertie en double. `M`
  ou une valeur vide donne null.
- **Seuil d’ancienneté.** `max_metar_age_min` reste un paramètre obligatoire,
  sans valeur par défaut. Au-delà du seuil, le vent, la visibilité et l’orage
  sont nuls. L’âge est conservé. À la borne, le rapport reste utilisable.
  Le seuil retenu est **90 min** (`MAX_METAR_AGE_MIN` dans
  `src/common/features.py`), à passer tel quel au batch et au streaming.
  Les rapports METAR de routine sont horaires : 90 min tolère un rapport
  manquant sans utiliser une observation de plus d’une heure et demie, et
  n’écarte que 0,12 % des rapports à l’origine et 0,048 % au hub.

  Mesure de A sur Silver 2024 (`python -B -m src.ml.metar_age --data-dir data
  --spark-memory 2g`, 40,94 s avec 2 Go), sur 1 395 411 vols entrants, tous
  avec un rapport de chaque côté :

  | Côté | p50 | p90 | p95 | p99 | p99,9 | max | > 60 min | > 90 min | > 120 min | > 180 min | > 360 min |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | Origine | 24 | 52 | 56 | 59 | 108 | 17 675 | 2 395 (0,1716 %) | 1 674 (0,12 %) | 1 195 (0,0856 %) | 872 (0,0625 %) | 424 (0,0304 %) |
  | Hub | 24 | 52 | 57 | 59 | 60 | 603 | 972 (0,0697 %) | 667 (0,0478 %) | 450 (0,0322 %) | 225 (0,0161 %) | 96 (0,0069 %) |

  Âges en minutes, minimum 1 min des deux côtés.
- **Limite : affectation de l’avion.** BTS ne publie que l’affectation finale
  (`Tail_Number`). La V1 l’accepte comme connue à `T`. Un changement d’avion
  décidé à cause d’un retard peut donc refléter l’issue. Seule la condition sur
  l’arrivée réelle de `P` est vérifiée au moment de `T`. Cette limite sera
  rappelée dans le chapitre ML.

[review25]: https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/25#pullrequestreview-6206784927

## `gold.ml_connection_features`

`GOLD_CONNECTION_FEATURES_SCHEMA` déclare la version 1 proposée. Une ligne
par `connection_id` dans le batch Gold. Clés et contexte du score :
`connection_id` (`string`), `hub` (`string`) et `in_crs_dep_ts_utc` (`timestamp`).
Les 29 features de la proposition sont listées ci-dessus, `hub` figurant une
seule fois dans le schéma. Les catégories sont des chaînes, les indicateurs
binaires et heures civiles des entiers, les mesures continues des doubles.

| Colonne supplémentaire | Type | Règle |
| --- | --- | --- |
| `missed` | `int`, nullable | Label Silver repris tel quel, selon la définition §3. Les lignes sans label restent observables et sont exclues de l’entraînement et de l’évaluation du classifieur. |
| `in_arr_delay_min` | `double`, nullable | Cible Silver du régresseur reprise telle quelle. |
| `split` | `string` | Selon le mois UTC de `T` en 2024 : `train` janvier–septembre, `valid` octobre, `test` novembre–décembre. |
| `year`, `month` | `int` | Année et mois UTC de `T`, extraits en session Spark UTC. Delta partitionne par `year`, `month`, puis `hub`. |

A assemble les cibles et les partitions pour la lecture batch de Silver.
Le streaming importe le même contrat et fournit les mêmes colonnes lorsqu’il
écrit vers Gold. Les cibles restent nulles tant qu’elles sont indisponibles.
La réconciliation doit préserver les cibles déjà établies. Les lecteurs
projettent les colonnes utiles et filtrent les partitions. Les lots de calcul
documenteront volumes lus, durées et mémoire Spark bornée (complication 6).
[Contrat ML][contract], [définition §3][label], [CDC v2][cdc].

## Test de parité prévu (`tests/test_parity.py`)

1. Figer hors Git des entrées communes identifiées par leur version, mêmes
   partitions, observations, limites d’historique et seuil météo. Garder le
   contexte historique nécessaire avant les premières paires de l’échantillon.
   Couvrir une météo récente, une ancienne et une absente, un fait à `T`, une
   rotation de part et d’autre de `T`, un changement d’heure et de mois.
2. Faire passer le même échantillon par le batch et le rejeu streaming.
   Les deux appellent la fonction commune et produisent le même schéma et
   la même version. Comparer la projection de features après que les deux
   chemins disposent des mêmes événements.
3. Exiger les mêmes clés, sans doublons, puis comparer les valeurs et les
   valeurs nulles colonne par colonne, sans tolérance. Utiliser les mêmes
   types et des réductions déterministes pour tenir l’écart zéro. Signaler
   la clé et le champ de chaque divergence. Tester à part un événement tardif
   et documenter tout écart d’agrégat lié à son arrivée, comme le prévoit le CDC.
4. Brancher le test automatisé dans le DAG Airflow et l’exécuter avant chaque
   démo. A et B figeront aussi `data/sample-gold/` et ses agrégats pour C,
   hors Git. [CDC v2][cdc], [contrat ML][contract].

## Points ML conservés pour les lots suivants

B prévoit un échantillonnage et des métriques par vol entrant. La revue
Silver rapporte 91 716 902 paires pour 1 395 411 entrants, soit environ 66
sortants par entrant. Les résultats par entrant pourront s’appuyer sur la
jointure de `connection_id` avec `in_flight_id` dans Silver.
Le taux de positifs parmi les paires labellisées est d’environ 7,26 %
(environ 1:12,8). B conserve le GBT pondéré et la PR-AUC avec précision,
rappel et matrice de confusion. La baseline « toujours négatif » reste
une référence. Son accuracy d’environ 92,7 % n’est pas la métrique retenue.
[Revue de B][review], [complément de B][comment], [contrat ML][contract].

[issue]: https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/24
[cdc]: ../CAHIER_DES_CHARGES.md
[contract]: contrat-donnees-ml.md
[silver]: dictionnaire-silver.md
[allow]: features-autorisees.md
[label]: definition-correspondance.md#3-attribuer-le-label-missed
[review]: https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/23#pullrequestreview-6206568261
[comment]: https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/23#issuecomment-7446894804
