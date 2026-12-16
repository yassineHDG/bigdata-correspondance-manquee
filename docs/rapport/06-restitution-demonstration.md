# 6. Restitution et démonstration

*Lot 4 · rédaction C · cible : 2,5 pages. Références `[Rn]` : voir [references-lot4.md](references-lot4.md). Complication du CDC traitée : 7 (simulation par rejeu, côté restitution).*

La plateforme restitue ses résultats par quatre canaux : des tableaux de bord **Superset** sur la validation du modèle, un tableau **Grafana** sur le flux de démonstration, une **API de lecture** et une **application opérateur** à trois vues. Ces canaux ne décrivent pas la même population. Superset lit les scores d'**octobre 2024** (validation, 8 464 164 paires scorées). L'application opérateur et Grafana lisent le **rejeu du 1er juillet 2024** (fenêtre nominale [12 h 00, 12 h 05[ UTC, 98 départs, 5 546 correspondances scorées). Un chiffre de l'un ne se lit donc pas dans l'autre [R26][R27].

## 6.1 Superset : la validation d'octobre 2024

Le tableau de bord Superset est provisionné par un script versionné (`docker/superset/provision.py`, rejouable sans doublon) à partir de tables de service Postgres [R26]. Il porte cinq panneaux prédictifs.

**T6 · Panneaux Superset et ce qu'ils affichent (validation d'octobre 2024, seuil 0,143, run gelé `2030ee9f`)**

| Panneau | Table ou source | Contenu | Réserve |
| --- | --- | --- | --- |
| Part prédite par hub | `daily_hub_levels` | part des paires par niveau (élevé ≥ 0,143 ; moyen de 0,07 inclus à 0,143 exclu ; faible < 0,07) et par hub | scores d'octobre uniquement, test non scoré |
| Précision et rappel | `config/model_validation_v1.json` | **30,03 %** et **48,20 %** au seuil 0,143 | mesurés sur la validation, jamais sur le test |
| Coût relatif | `model_cost_validation` | 435 963 faux positifs × 1 + 201 098 faux négatifs × 6 = **1 642 551** unités relatives | hypothèse posée après coup, elle ne justifie pas le seuil ; aucun coût en euros |
| Délai alerte / arrivée | aucune | « non mesurable aujourd'hui » | le schéma des alertes n'a pas d'instant d'émission ; `emitted_at` en UTC est proposé |
| Alternatives | application opérateur | renvoi vers l'application | disponibilité non vérifiée |

Sources : [R26][R28]. Sur les 8 464 164 paires scorées, 7,90 % sont de niveau élevé, 7,85 % moyen et 84,25 % faible [R28]. Un niveau **faible** ne veut pas dire « sûr » : la matrice de validation compte 201 098 faux négatifs, soit des correspondances ratées que le modèle n'a pas signalées. Un graphique distinct, le taux observé `daily_hub_risk`, est un agrégat calculé sur la Gold et ne dépend pas du modèle [R26].

*Figure F4a · Tableau de bord Superset sur volume neuf, tables complètes. À fournir par B ; la légende indique la table, la fenêtre (octobre 2024) et l'unité.*

## 6.2 Grafana : le flux de démonstration

Le tableau « Vols – flux de démonstration » suit le rejeu : état du broker Kafka (1), nombre de messages du topic `vols` (98) et du topic `alertes`, et état du job Spark de scoring [R29]. L'offset du topic `alertes` vaut **1 057**, soit 1 041 messages et 16 marqueurs de transaction : l'offset mesure l'activité du topic, pas un nombre d'alertes. Le nombre d'alertes est celui de la table Delta (1 041), recoupé par 1 041 messages lus en `read_committed` [R29].

Deux limites sont connues et non corrigées. Les couleurs du tableau sont parfois trompeuses (des compteurs en rouge, un « 0 » du job Spark en vert, alors que 0 est normal avec `--available-now`). Le scoring continu sur la Gold complète est lent : environ 0,25 ligne par seconde, des lots de 320 à 375 s contre un déclencheur de 10 s, cause non analysée [R29].

*Figure F4b · Tableau Grafana après le rejeu de référence. À fournir par B.*

## 6.3 L'API de lecture et l'application opérateur

L'API de lecture est en lecture seule : elle n'écrit jamais dans le lakehouse et ne charge jamais le modèle. Elle sert un **extrait figé du rejeu** (six tables, environ 750 Ko, rangé hors Git) : 5 546 correspondances scorées, 12 hubs, instants de décision de 12 h 00 à 12 h 03 UTC [R27][R30].

L'application opérateur présente trois vues, avec un bandeau permanent « Démonstration – flux rejoué à partir de données historiques, passagers fictifs ». Aucun passager n'est représenté : l'application montre des correspondances (vols, marge, score), jamais des personnes [R30].

- **Liste des correspondances.** Triées par probabilité estimée de correspondance manquée, avec les niveaux **élevé** (1 041), **moyen** (801) et **faible** (3 704), toujours indiqués par un libellé, une icône et une couleur. Le seuil d'alerte (0,143) et les mesures de validation (30,03 % et 48,20 %, octobre 2024) sont rappelés sur la page.
- **Détail d'une correspondance.** Probabilité estimée, valeurs connues à l'instant de décision (regroupées en cinq familles et présentées comme des valeurs, non comme des contributions du modèle), importance globale du modèle par famille, et suggestions à valider par un opérateur. Chaque suggestion porte la mention « **disponibilité non vérifiée** » et le bouton s'appelle « Proposer à l'opérateur » : l'application recommande, elle ne réserve rien.
- **Aéroports.** Pour chacun des hubs, le nombre de correspondances par niveau et la part estimée en risque élevé, avec un lien vers la liste filtrée.

Les alternatives sont les vols postérieurs sur la même route, triés par heure de départ prévue. Dans l'extrait, elles vont du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC (22 272 lignes) : ce ne sont pas tous des vols du même jour, et l'écran le dit [R30][R31]. Pour la correspondance CID → CLT → ORD de la démonstration, huit alternatives sont affichées.

*Figure F4c · Application opérateur sur `main` (liste, détail avec alternatives, aéroports), prises à 1280 × 800 sur l'extrait figé. Captures de C, hors Git.*

## 6.4 La démonstration chronométrée

La démonstration suit un script en six étapes (démarrage Compose, rejeu, scoring et alertes, Grafana, Superset, application opérateur), chacune avec sa commande, son résultat attendu et sa limite [R32]. Elle a été répétée de bout en bout par B le 15 décembre 2026 (16 CPU, 20 Go de RAM côté WSL2, Docker 29.2.1, SHA `116f3fc`) [R32].

**T7 · Chrono des six étapes (répétition du 15 décembre 2026)**

| Étape | Durée | Résultat observé |
| --- | ---: | --- |
| 1 · Démarrage Compose | 62,3 s | services démarrés |
| 2 · Rejeu | 61,7 s | 98 départs (producteur seul : 46,75 s) |
| 3 · Scoring et alertes | 510,0 s | 5 546 scores, 1 041 alertes, 1 041 messages Kafka |
| 4 · Grafana | 23,9 s | dont 20 s d'attente ; offset 1 057 |
| 5 · Superset | non chronométrée | vérification visuelle : 5 panneaux, coût « 1 642 551 » |
| 6 · Application opérateur | 2,2 s | 5 546 correspondances, 12 aéroports, 1 041 / 801 / 3 704 |
| **Total** | **739 s avec comptages, 660 s sans** | |

Deux nuances accompagnent ce total. Les 660 s additionnent les étapes 1, 2, 3, 4 et 6 : l'étape 5 n'est pas chronométrée. Le scoring et les alertes (510 s, l'étape qui domine) ont tourné dans l'image `vols-airflow`, faute de Java dans l'environnement WSL de B. Cette durée est celle d'un **rejeu de cinq minutes** en `--available-now`, pas celle d'un scoring continu sur la Gold complète, plus lent encore [R29][R32]. Elle ne se compare pas à la durée de la recette batch complète (section 3.4), qui répond à une autre question.
