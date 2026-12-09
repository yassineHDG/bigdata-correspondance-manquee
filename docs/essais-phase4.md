# Essais de la phase 4

Les mesures de C correspondent aux tests de revue sur fixtures. Les exécutions sur snapshots figés sont indiquées séparément.

| Essai | A · Yassine | B · Youssef | C · Mehdi |
| --- | --- | --- | --- |
| 1 · Kafka et fumée | non mesuré | non mesuré | Broker isolé et fumée réussie, durée non mesurée |
| 2 · Producteur | 20 s, rejeu de 98 départs sur la fenêtre de 5 min à 60× | non mesuré | 62,81 s, trois tests sur fixtures |
| 3 · Scoring streaming | 54,52 s, dix tests sous WSL | non mesuré | 137,20 s en UTC et 149,50 s en Africa/Casablanca, dix tests streaming et anti-fuite sous Linux |
| 4 · Alertes Gold et Kafka | 34,40 s, deux tests sur broker isolé | non mesuré | 81,94 s, deux tests avec Delta temporaire et Kafka isolé |
| 5 · Parité | ~277 s, snapshots figés, rapporté par A | non mesuré | 363,53 s, cas tardif passé, deux tests sur données externes ignorés |
| 6 · Reprise contre témoin | 1 231,24 s, test complet rapporté par A | non mesuré | non mesuré, faute de prérequis pour le test complet |
| 7 · Démo complète sur main | non mesuré | non mesuré | non mesuré |
| Référence · Entraînement GBT complet | 3 h 36 min, rapporté par A | non mesuré | non mesuré |

Sources de C [lot 2](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/35#pullrequestreview-6242953358), [lot 3](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/36#pullrequestreview-6244827671), [lot 4](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/37#pullrequestreview-6245205165), [lot 5](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/38#pullrequestreview-6256961462). Le [lot 6](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/39) consigne le test complet rapporté par A.

Les cases « non mesuré » indiquent qu’aucune durée n’est disponible dans ce relevé. Pics RAM, CPU et latence sur la fenêtre de démo non mesurés. [Demande de mesures à A et B](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/33#issuecomment-7549326117)
