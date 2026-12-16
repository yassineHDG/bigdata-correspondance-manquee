# 5. Résultats, niveaux de risque et coût

## 5.1 Résultats du run gelé

Les métriques ci-dessous reposent sur les paires labellisées du modèle v1 du run gelé `2030ee9f`. La précision mesure la part d’alertes qui correspondent à une paire effectivement ratée. Le rappel mesure la part des correspondances ratées qui ont déclenché une alerte. La PR-AUC résume le compromis précision–rappel sur les différents seuils. [R18, R20](references-lot3.md)

**Tableau T4 — Métriques publiées du run `2030ee9f`.** Les décisions du GBT utilisent le seuil gelé 0,143. Les résultats sont repris de la publication de référence [R20].

| Indicateur | Validation, octobre 2024 | Test, novembre–décembre 2024 |
| --- | ---: | ---: |
| PR-AUC du GBT | 0,3528 | 0,4104 |
| Précision | 30,03 % | 31,89 % |
| Rappel | 48,20 % | 55,41 % |
| F1 | 0,3701 | 0,4048 |
| PR-AUC de la baseline « toujours négatif » | 0,0462 | 0,0578 |

Le point retenu franchit la contrainte de précision sur la validation et détecte environ la moitié des correspondances ratées. La matrice de validation publiée par B compte **187 136 vrais positifs**, **435 963 faux positifs**, **201 098 faux négatifs** et **7 579 008 vrais négatifs**, soit **8 403 205 paires labellisées**. La publication synthétique [R20] ne donne pas les comptes de la matrice du test. Ce chapitre reprend uniquement les métriques de test déjà publiées, sans nouveau calcul ni re-scoring. [R21, R22](references-lot3.md)

Le run Airflow de recette `42883f64` a obtenu un seuil de **0,144**. Les résultats du tableau T4 et le coût de la section 5.2 sont ceux du run gelé `2030ee9f`, au seuil de **0,143**. [R20, R23](references-lot3.md)

## 5.2 Niveaux de risque et coût relatif

Le seuil d’alerte définit le niveau élevé. La borne **0,07** sert à subdiviser les autres scores pour leur présentation à l’opérateur. Elle a été fixée par convention. Les parts ci-dessous utilisent toutes les paires scorées d’octobre. Les métriques de classification et le coût utilisent les paires labellisées. [R21, R22](references-lot3.md)

**Tableau T5 — Niveaux de risque et coût relatif sur la validation d’octobre 2024.** Scoring batch #59 et comptes publiés pour Superset [R21, R22].

| Niveau ou mesure | Règle | Résultat sur octobre 2024 |
| --- | --- | ---: |
| Élevé | Score ≥ 0,143 | 668 860 paires (7,90 %) |
| Moyen | 0,07 ≤ score < 0,143 | 664 256 paires (7,85 %) |
| Faible | Score < 0,07 | 7 131 048 paires (84,25 %) |
| Coût relatif | 435 963 FP × 1 + 201 098 FN × 6 | 1 642 551 unités relatives |

Un niveau faible laisse subsister un risque de correspondance ratée. Le coût présente une **hypothèse post-hoc** où un faux négatif pèse six fois un faux positif. Il illustre un arbitrage métier en unités relatives. La règle de sélection du seuil reste celle décrite en section 4.3. Les parts utilisées dans le panneau prédictif Superset décrivent la validation d’octobre. L’application opérateur montre un extrait du rejeu du 1er juillet 2024. [R21, R22, R24](references-lot3.md)

## 5.3 Importances globales

La rotation de l’avion arrive en tête des familles d’importance, suivie de la catégorie « Autres », de la marge de correspondance, de la météo et de l’historique de la route. Ces parts proviennent du regroupement des importances des variables du GBT v1. Elles décrivent le modèle sur l’ensemble des arbres. L’écran de détail présente séparément les valeurs de la paire à l’instant de décision. [R25](references-lot3.md)

![Figure F3. Importance globale du modèle v1 par famille](figures/f3-importance-globale.svg)

*Figure F3 — Importance globale du modèle v1 par famille, en pourcentage des importances regroupées. Source : export versionné du GBT v1, run `2030ee9f` [R25].*
