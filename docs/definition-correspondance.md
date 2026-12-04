# Définition de la correspondance ratée

**Statut.** À relire par A (Yassine), B (Youssef) et C (Mehdi). A et B
co-signent la définition et C trace sa validation avant le code Silver
du label et tout nouveau travail ML qui l’utilise. Voir le [CDC v2, §5,
§7 et §11.2](../CAHIER_DES_CHARGES.pdf) et l’[issue #17](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/17).

## 1. Périmètre et seuil

La V1 utilise les vols intérieurs américains sans escale de la table BTS
Reporting Carrier On-Time Performance pour 2024. Le
[périmètre versionné](../config/perimeter.yaml) retient les compagnies
déclarantes AA, DL et UA et les hubs ATL, DFW, ORD, DEN, CLT, EWR, SFO,
LAX, MIA, IAH, DTW et PHX. Le hub de la correspondance appartient à
cette liste. Chaque correspondance est une paire reconstruite de vols.
BTS ne fournit pas d’itinéraire passager. Sources établies dans le
[CDC v2, §4 et complication 1](../CAHIER_DES_CHARGES.pdf) et le
[contrat ML](contrat-donnees-ml.md#réponses-de-a-3-décembre-2026).

Le temps minimum de correspondance (MCT) est **45 minutes pour tous les
hubs en V1**, selon la règle de projet du contrat ML. Le seuil
international de 60 minutes est hors périmètre.

## 2. Former une paire candidate

- La destination du vol entrant est l’origine du vol sortant et désigne
  le même hub. Le jour local de **l’arrivée prévue de l’entrant** doit
  être le même que celui du **départ prévu du sortant**, dans le fuseau
  IANA du hub. Une escale prévue qui franchit minuit au hub est exclue.
- L’escale prévue est le départ prévu du sortant moins l’arrivée prévue
  de l’entrant. Elle doit être comprise entre le MCT et **4 heures**,
  bornes incluses. Une durée prévue inférieure à 45 minutes ou
  supérieure à 4 heures est hors définition. Si un horaire prévu est
  absent ou indéterminé, la paire ne peut pas être déclarée admissible.
- Silver conserve pour chaque horaire l’instant UTC et l’heure locale.
  La date civile est comparée au hub. Les durées sont calculées entre
  instants en UTC, avec le fuseau issu du référentiel des aéroports.
  Cette règle distingue les deux occurrences d’une heure répétée au
  passage à l’heure d’hiver. Si le passage à l’heure d’été rend un
  horaire impossible, ou si un horaire ambigu ne peut être résolu,
  aucun instant ne doit être supposé.

Le [CDC v2, complications 1 et 4](../CAHIER_DES_CHARGES.pdf) fixe les
critères et la conservation des deux horaires. L’usage des **dates
prévues locales au hub** précise ici le sens de « le même jour » et
maintient l’éligibilité indépendante de l’issue réelle.

## 3. Attribuer le label `missed`

Appliquer les règles suivantes dans l’ordre, après l’examen de
l’admissibilité de la paire.

| Situation | Résultat |
| --- | --- |
| Paire hors définition | Aucune correspondance, aucun label. |
| Vol entrant annulé ou arrivée réelle au hub non établie | Paire non labellisée. L’annulation de l’entrant est prioritaire, y compris lorsque le sortant est annulé. |
| Vol entrant arrivé au hub et vol sortant annulé | `1`, même en l’absence d’heure réelle de départ. |
| Arrivée réelle au hub connue et vol sortant parti avant celle-ci | `1`. |
| Les deux instants réels sont connus et la marge réelle est inférieure à 45 min | `1`. |
| Les deux instants réels sont connus et la marge réelle est au moins égale à 45 min | `0`. |
| Départ réel du sortant absent et annulation non établie | Paire non labellisée, faute de pouvoir appliquer la règle. |

La marge réelle est le départ réel du sortant moins l’arrivée réelle de
l’entrant, en UTC. Un changement de jour **réel** ne remet pas en cause une
paire admise sur ses horaires prévus. Le
[CDC v2, complication 1](../CAHIER_DES_CHARGES.pdf) fixe le test du MCT,
l’annulation du sortant et le départ avant l’arrivée effective. Il
demande de documenter l’annulation de l’entrant. La décision retenue ici
est de laisser la paire non labellisée lorsque l’arrivée réelle au hub
manque, car le test du CDC ne peut pas s’appliquer. Les paires non
labellisées, y compris celles dont l’entrant est annulé, sont exclues du
jeu d’entraînement du classifieur. Silver les compte et rend compte des
exclusions par motif, en distinguant au minimum l’annulation de
l’entrant des horaires réels manquants. Les paires non labellisées et
les paires hors définition n’entrent pas dans le dénominateur du taux de
`missed = 1`. Le
[contrat ML](contrat-donnees-ml.md#ce-que-b-attend-de-silver) réserve le
label binaire `0/1` aux correspondances labellisées.

## 4. Jeu de test à encoder dans `tests/test_label.py`

Ces dix cas sont entièrement fictifs et écrits à la main. Toutes les
paires concernent le hub ATL et relèvent du périmètre domestique. Les
heures sont locales au hub (`America/New_York`). Pour les cas 1 à 9,
**J** désigne le 1er juillet 2024 et **J+1** le lendemain. Au cas 10,
la date est le 3 novembre 2024. Les indications EDT et EST distinguent
les deux occurrences de l’heure locale. Un tiret indique un horaire
réel absent. Les deux colonnes d’horaires donnent l’arrivée de l’entrant
puis le départ du sortant. Les résultats appliquent le
[CDC v2, complications 1 et 4](../CAHIER_DES_CHARGES.pdf) et le MCT V1
du [contrat ML](contrat-donnees-ml.md#réponses-de-a-3-décembre-2026).

| Cas | Arrivée / départ prévus | Arrivée / départ réels | État particulier | Résultat attendu |
| --- | --- | --- | --- | --- |
| 1. Borne basse incluse | J 10:00 / J 10:45 | J 10:00 / J 10:45 | Escale prévue et marge réelle de 45 min | Paire admise, `missed = 0` |
| 2. Borne haute et date UTC | J 18:30 / J 22:30 | J 18:40 / J 22:30 | Escale prévue de 4 h, dates UTC différentes mais même date locale | Paire admise, `missed = 0` |
| 3. Minuit réel, marge insuffisante | J 22:30 / J 23:30 | J 23:45 / J+1 00:29 | Paire prévue le même jour, marge réelle de 44 min | Paire admise, `missed = 1` |
| 4. Sortant annulé | J 10:00 / J 11:00 | J 10:15 / — | Entrant arrivé, sortant annulé | Paire admise, `missed = 1` |
| 5. Sortant déjà parti | J 10:00 / J 11:00 | J 11:10 / J 11:00 | Marge réelle négative | Paire admise, `missed = 1` |
| 6. Entrant annulé | J 10:00 / J 11:00 | — / J 11:00 | Entrant annulé, sortant parti | Paire candidate non labellisée |
| 7. Minuit prévu au hub | J 23:40 / J+1 00:40 | — / — | Escale prévue de 60 min, dates locales différentes malgré une même date UTC | Aucune correspondance |
| 8. Escale prévue sous le MCT | J 10:00 / J 10:44 | — / — | Escale prévue de 44 min | Aucune correspondance |
| 9. Escale prévue au-delà de 4 h | J 10:00 / J 14:01 | — / — | Escale prévue de 4 h 01 | Aucune correspondance |
| 10. Heure répétée | 01:15 EDT / 01:15 EST | 01:30 EDT / 01:15 EST | Instants prévus 05:15Z / 06:15Z et réels 05:30Z / 06:15Z | Paire admise, `missed = 0` |

## 5. Validation humaine

- A (Yassine) — relecture et co-signature à consigner.
- B (Youssef) — relecture et co-signature à consigner.
- C (Mehdi) — relecture et validation à consigner.
