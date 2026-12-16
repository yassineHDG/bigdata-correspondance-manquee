# 2. Sources, qualité et label

*Lot 2 · rédaction B · cible : 3 pages. Références `[Rn]` : voir [references-lot2.md](references-lot2.md). Complications du CDC traitées : 1 (label), 4 (fuseaux et heure d'été) et 6 (volumes et mémoire).*

## 2.1 Deux sources publiques

Le projet s'appuie sur deux sources publiques [R6] :

- les statistiques de ponctualité du **Bureau of Transportation Statistics** (US DOT/BTS, table Reporting Carrier On-Time Performance), un fichier ZIP par mois de 2024 ;
- les observations météo **METAR** de l'**Iowa Environmental Mesonet** (IEM), une archive CSV par mois.

Aucune donnée personnelle n'est utilisée : une ligne décrit un vol ou un rapport météo, et l'immatriculation `Tail_Number` désigne un avion, pas une personne [R6].

## 2.2 Réduction du périmètre (Bronze)

Le filtre s'applique en deux temps : le code compagnie (`Reporting_Airline` ∈ {AA, DL, UA}), puis le hub (origine ou destination dans les 12 hubs ; un vol entre deux hubs compte une fois) [R3][R5]. Sur l'année 2024, les volumes mesurés à l'ingestion sont :

| Population (2024) | Lignes | Part des lignes lues |
| --- | ---: | ---: |
| Lignes BTS lues | 7 079 061 | 100 % |
| Après filtre compagnie | 2 753 931 | 38,90 % |
| Après filtre hub (lues dans Bronze) | 2 341 828 | 33,08 % |

Le taux de réduction global est de **66,92 %** [R3]. Côté météo, Bronze contient **1 737 433 observations** issues de 12 CSV, pour **165 stations** : les 12 hubs et les 153 origines hors hubs retenues. Les 1 980 couples station–mois attendus (165 × 12) sont tous présents, après vérification des anciens identifiants de stations dans le catalogue IEM (FCA → GPI, PBI → DJT) [R3].

L'ingestion est idempotente : une relance redonne les mêmes volumes et des journaux Delta identiques (SHA-256). Une ingestion fraîche des deux tables a duré **204,09 s**, mesurées de la première extraction du CSV BTS à la dernière écriture Delta des vols, hors préparation des filtres, affichage des compteurs et nettoyage [R3]. Cette durée n'est pas comparable à celle de la tâche `bronze` du run complet (section 3), dont le périmètre de mesure diffère.

## 2.3 Silver : qualité, horodatages et fuseaux

Le build Silver admet **2 337 474 vols** sur 2 341 828 ; les **4 354 rejets** ont tous le même motif, `unresolved_scheduled_times` (horaire prévu irrésoluble). Les 1 737 433 observations METAR sont toutes admises. Les contrôles Great Expectations et les tables de rejets concordent [R3][R9].

**Fuseaux et heure d'été (complication 4).** Chaque horaire est conservé en deux formes : l'instant **UTC** et l'heure **locale** de l'aéroport (fuseau IANA du référentiel). Les durées se calculent entre instants UTC, ce qui distingue les deux occurrences d'une heure répétée au passage à l'heure d'hiver. Si un horaire est impossible (passage à l'heure d'été) ou ambigu sans pouvoir être résolu, **aucun instant n'est supposé** : le vol est rejeté et journalisé [R2][R9]. 

**Jointure météo en UTC.** Pour chaque vol entrant, Silver associe à l'origine et au hub le dernier rapport METAR de la station **strictement avant T**. Une seconde association, dite horaire, ne retient ce rapport que s'il appartient à la même heure UTC que T. Un contrôle Great Expectations vérifie ces deux règles sur tous les vols avant l'écriture et **bloque** celle-ci en cas d'association invalide ; il en a relevé zéro [R3][R9]. Résultats sur les 1 395 411 vols Silver entrants :

- rapport strictement antérieur à T absent : 0 à l'origine et 0 au hub ;
- association horaire vide : 1 202 649 vols à l'origine (86,19 %) et 1 202 367 au hub (86,17 %). Ce taux élevé découle de la définition : l'association horaire exclut tout rapport d'une heure UTC précédente, par exemple 09 h 55 UTC pour un T de 10 h 00 UTC, qui reste pourtant le dernier rapport antérieur à T [R3].

**Rotation de l'avion.** Le vol précédent d'un même avion (`Tail_Number`) est retrouvé dans le périmètre, ordonné par départ prévu UTC. Il manque pour les tronçons hors périmètre, et 11 495 vols Bronze sur 2 341 828 (0,49 %) n'ont pas d'immatriculation [R3][R9].

**Volumes et mémoire (complication 6).** Les jobs Spark tournent avec une mémoire bornée (2 Go dans les commandes de référence), sur une copie des entrées placée sur un disque Linux sous WSL [R3].

## 2.4 Le label : définir « correspondance ratée »

Le label est fixé par un document de définition versionné, qui précède le code Silver du label [R2].

**Former une paire.** La destination du vol entrant est l'origine du vol sortant (le hub). Le **jour local de l'arrivée prévue** de l'entrant doit être le même que celui du **départ prévu** du sortant, dans le fuseau du hub : une escale prévue qui franchit minuit est exclue. L'escale prévue, départ prévu du sortant moins arrivée prévue de l'entrant, doit être comprise entre **45 minutes** (MCT de la V1, identique pour tous les hubs) et **4 heures**, bornes incluses [R2]. L'éligibilité ne dépend que des horaires prévus, donc jamais de l'issue réelle.

**Attribuer le label `missed`** (règles appliquées dans cet ordre) [R2] :

| Situation | Résultat |
| --- | --- |
| Entrant annulé, ou arrivée réelle au hub non établie | Paire non labellisée (l'annulation de l'entrant est prioritaire) |
| Entrant arrivé, sortant annulé | `missed = 1` |
| Sortant parti avant l'arrivée réelle de l'entrant | `missed = 1` |
| Marge réelle (départ réel du sortant − arrivée réelle de l'entrant) < 45 min | `missed = 1` |
| Marge réelle ≥ 45 min | `missed = 0` |
| Départ réel du sortant absent et annulation non établie | Paire non labellisée |

Un changement de jour **réel** ne remet pas en cause une paire admise sur ses horaires prévus. Les paires non labellisées sont exclues de l'entraînement et du dénominateur du taux de `missed = 1`. Dix cas limites écrits à la main (bornes de 45 min et de 4 h, minuit, entrant annulé, heure répétée du 3 novembre 2024) sont encodés dans `tests/test_label.py` [R2][R14].

## 2.5 Résultats sur les paires de 2024

Le tableau T1 réunit les mesures de qualité Silver et de label. **Toutes les valeurs portent sur l'année 2024 entière**, mois de test inclus (novembre et décembre) : ce sont des mesures de qualité des données, pas des statistiques d'évaluation du modèle.

**T1 · Réduction du périmètre et qualité Silver, année 2024 (toutes périodes)**

| Mesure | Numérateur / dénominateur | Taux |
| --- | ---: | ---: |
| Réduction BTS (lignes lues → après filtre hub) | 4 737 233 / 7 079 061 | 66,92 % |
| Vols Bronze rejetés par Silver (`unresolved_scheduled_times`) | 4 354 / 2 341 828 | 0,19 % |
| Vols Bronze sans `Tail_Number` renseigné | 11 495 / 2 341 828 | 0,4909 % |
| Paires admissibles | 91 716 902 | n. a. |
| Paires sans label, entrant annulé | 1 221 101 / 91 716 902 | 1,3314 % |
| Paires sans label, heure réelle non établie | 5 496 / 91 716 902 | 0,0060 % |
| Paires labellisées | 90 490 305 / 91 716 902 | 98,66 % |
| **Labels positifs parmi les paires labellisées (toutes périodes 2024)** | **6 565 693 / 90 490 305** | **7,2557 %** |
| Vols Silver entrants sans METAR antérieur à T, origine / hub | 0 / 1 395 411 | 0,0000 % |
| Vols Silver entrants sans METAR dans la même heure UTC que T, origine | 1 202 649 / 1 395 411 | 86,1860 % |
| Vols Silver entrants sans METAR dans la même heure UTC que T, hub | 1 202 367 / 1 395 411 | 86,1658 % |

*Lecture : les 90 490 305 paires labellisées, 1 221 101 paires dont l'entrant est annulé et 5 496 paires à heure réelle non établie font bien 91 716 902 paires. Le taux de 7,2557 % est un taux sur toutes les périodes ; il n'est pas le taux d'un sous-ensemble d'entraînement, de validation ou de test. Sources : [R3] (mesures Silver), [R9] (définitions des taux).*

Aucun taux de label n'est rapporté ici par période d'évaluation ; les populations et dénominateurs de l'évaluation sont présentés avec les résultats (section 5).

## 2.6 Limites des données

- **Régionaux et rotation** : les exploitants régionaux et les tronçons hors périmètre sont absents, ce qui peut réduire la couverture des correspondances et des rotations. L'affectation finale BTS de l'avion peut refléter une réaffectation connue après T [R3].
- **Statuts d'annulation** : Silver ne date pas leur publication ; la V1 les date à l'arrivée prévue + 24 h, par convention. Sur trois instants de contrôle, la couverture des statuts disponibles pour les routes au départ des 12 hubs est de 96,43 %, 96,50 % et 97,15 % [R3].
- **Écarts documentaires** : le cahier des charges parle de « vols postérieurs le même jour » pour les alternatives ; dans la plateforme, les alternatives vont du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC et l'application dit désormais « parfois le lendemain » [R1][R6]. Cet écart est documenté dans le chapitre de gouvernance [R6].
