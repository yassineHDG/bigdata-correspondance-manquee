# Références du lot 4 (sections 6 et 7)

La numérotation prolonge provisoirement celle des lots 2 et 3 (R1 à R25). Le lot 5 fusionne et renumérote. Les chemins relatifs désignent les sources du dépôt sur `main` au commit `ec6a824`.

| Réf. | Source | Usage dans le rapport |
| --- | --- | --- |
| R26 | [Superset : décisions et panneaux](../superset.md) et [`docker/superset/provision.py`](../../docker/superset/provision.py) | cinq panneaux, tables, provisionnement idempotent, taux observé `daily_hub_risk` |
| R27 | [Gouvernance, limites de la simulation](../gouvernance.md#limites-de-la-simulation-par-rejeu) | fenêtre du rejeu, populations distinctes |
| R28 | [Dictionnaire Gold](../dictionnaire-gold.md), [`config/model_validation_v1.json`](../../config/model_validation_v1.json), [décisions Superset](../superset.md) et [recette du coût #61](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/61) | précision 30,03 % et rappel 48,20 %, niveaux, matrice de validation, coût 1 642 551, délai non mesurable, 36 % des ratées en faible |
| R29 | [Monitoring](../monitoring.md) | tableau Grafana, offset 1 057, 1 041 messages, lots de 320 à 375 s |
| R30 | [`frontend/src/`](../../frontend/src) et [`api/README.md`](../../api/README.md) | trois vues, mentions « disponibilité non vérifiée », « Proposer à l'opérateur », API en lecture seule |
| R31 | [Gouvernance, absence de données de disponibilité](../gouvernance.md#absence-de-données-de-disponibilité-des-sièges) | alternatives du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC |
| R32 | [Script de démonstration](../demo-46.md), sections « Relevé de la répétition (B, 15 décembre 2026) » et « Limites connues » | six étapes, durées, 739 s et 660 s, SHA `116f3fc`, couleurs par défaut de Grafana |
| R33 | [Gouvernance, RGPD et limites](../gouvernance.md) | sources, conservation, données synthétisées, système réel, sécurité de base, sièges |
| R34 | [Corps de la PR #62](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/62) et [conformité CDC, phase 5](../conformite-cdc.md) | balayage sur `22db143`, complications 8 et 9 |
| R35 | [Gouvernance](../gouvernance.md), [README, rejeu et watermark](../../README.md), [script de démonstration, étape 2](../demo-46.md) et [monitoring](../monitoring.md) | watermark de 5 minutes et limite de l'affectation BTS (gouvernance, README) ; accélération 60 × par `--speed 60` (démonstration, monitoring) |

Les captures F4a, F4b et F4c ne sont pas versionnées. F4c (application opérateur sur `main` à `ec6a824`, 1280 × 800) est rangée hors Git chez C ; F4a (Superset sur volume neuf) et F4b (Grafana) sont à fournir par B.
