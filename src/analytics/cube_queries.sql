-- Cube analytique Spark SQL sur Gold (CDC §4, Analytics).
--
-- src/analytics/cube.py enregistre la vue temporaire `gold` à partir de
-- gold.ml_connection_features, filtrée sur les parties du split demandées
-- (train seul par défaut, pour ne pas regarder le test). Chaque requête
-- commence par une ligne `-- name: <nom>` et s'écrit dans data/gold/cube/<nom>/.
--
-- Mesures communes :
--   pairs               paires de correspondance (labellisées ou non)
--   labelled_pairs      paires avec un label `missed` connu
--   missed_pairs        correspondances ratées
--   missed_rate         missed_pairs / labelled_pairs (paires non labellisées exclues)
--   in_arr_delay_mean   retard moyen à l'arrivée du vol entrant, en minutes
--   in_arr_delay_p90    90e centile de ce retard (approximation Spark)
--   in_late15_rate      part des paires dont le vol entrant arrive avec 15 min de
--                       retard ou plus ; dénominateur : paires dont le retard
--                       entrant est renseigné
--   layover_margin_mean marge moyenne (escale prévue moins MCT), en minutes
--
-- Toutes les mesures sont pondérées par paire, pas par vol entrant distinct :
-- un vol entrant qui alimente plusieurs paires compte une fois par paire.
-- in_arr_delay_mean, in_arr_delay_p90 et in_late15_rate décrivent donc le
-- retard subi par les correspondances, pas la ponctualité des vols entrants
-- (exemple de relecture, ATL novembre : 433/5 000 paires, 8,66 %, contre
-- 4/50 vols entrants distincts, 8,00 %).
--
-- `missed` et `in_arr_delay_min` sont des issues observées : le cube les
-- décrit, ils restent en liste noire comme features du modèle.

-- name: risk_cube
-- Retards et risques par aéroport de correspondance, route entrante, route
-- sortante, compagnie et heure locale de départ du vol sortant. La colonne
-- `grain` nomme les dimensions agrégées ; `all` est le total.
SELECT
  coalesce(nullif(concat_ws('+',
    if(grouping(hub) = 0, 'hub', NULL),
    if(grouping(in_origin) = 0, 'in_origin', NULL),
    if(grouping(out_dest) = 0, 'out_dest', NULL),
    if(grouping(in_carrier) = 0, 'in_carrier', NULL),
    if(grouping(out_crs_dep_hour_local) = 0, 'out_crs_dep_hour_local', NULL)
  ), ''), 'all') AS grain,
  hub,
  in_origin,
  out_dest,
  in_carrier,
  out_crs_dep_hour_local,
  count(*) AS pairs,
  count(missed) AS labelled_pairs,
  coalesce(sum(missed), 0) AS missed_pairs,
  avg(missed) AS missed_rate,
  -- Retard entrant pondéré par paire (voir l'en-tête), pas par vol entrant distinct.
  avg(in_arr_delay_min) AS in_arr_delay_mean,
  percentile_approx(in_arr_delay_min, 0.9) AS in_arr_delay_p90,
  avg(CASE WHEN in_arr_delay_min >= 15 THEN 1D
           WHEN in_arr_delay_min IS NOT NULL THEN 0D END) AS in_late15_rate,
  avg(layover_margin_min) AS layover_margin_mean
FROM gold
GROUP BY GROUPING SETS (
  (),
  (hub),
  (in_carrier),
  (hub, in_carrier),
  (in_origin, hub),
  (hub, out_dest),
  (out_crs_dep_hour_local),
  (hub, out_crs_dep_hour_local)
);

-- name: monthly_hub
-- Évolution mensuelle (mois UTC de l'instant de décision) par hub.
SELECT
  if(grouping(hub) = 0, 'month+hub', 'month') AS grain,
  month,
  hub,
  count(*) AS pairs,
  count(missed) AS labelled_pairs,
  coalesce(sum(missed), 0) AS missed_pairs,
  avg(missed) AS missed_rate,
  -- Retard entrant pondéré par paire (voir l'en-tête), pas par vol entrant distinct.
  avg(in_arr_delay_min) AS in_arr_delay_mean,
  percentile_approx(in_arr_delay_min, 0.9) AS in_arr_delay_p90,
  avg(CASE WHEN in_arr_delay_min >= 15 THEN 1D
           WHEN in_arr_delay_min IS NOT NULL THEN 0D END) AS in_late15_rate,
  avg(layover_margin_min) AS layover_margin_mean
FROM gold
GROUP BY GROUPING SETS ((month), (month, hub));
