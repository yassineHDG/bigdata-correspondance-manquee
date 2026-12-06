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
--   in_late15_rate      part des vols entrants arrivés avec 15 min de retard ou plus
--   layover_margin_mean marge moyenne (escale prévue moins MCT), en minutes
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
  avg(in_arr_delay_min) AS in_arr_delay_mean,
  percentile_approx(in_arr_delay_min, 0.9) AS in_arr_delay_p90,
  avg(CASE WHEN in_arr_delay_min >= 15 THEN 1D
           WHEN in_arr_delay_min IS NOT NULL THEN 0D END) AS in_late15_rate,
  avg(layover_margin_min) AS layover_margin_mean
FROM gold
GROUP BY GROUPING SETS ((month), (month, hub));
