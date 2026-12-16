<section class="paper" data-page="1">

# J’ai raté ma correspondance

**Rapport technique · Big Data décisionnel · EMSI**

A · Yassine | B · Youssef | C · Mehdi

## Sommaire

| Section | Page |
| --- | ---: |
| [1. Problématique et périmètre](#section1) | 2 |
| [2. Sources, qualité et label](#section2) | 3 |
| [3. Architecture Lambda et recette](#section3) | 6 |
| [4. Modèle et protocole d’évaluation](#section4) | 8 |
| [5. Résultats, niveaux de risque et coût](#section5) | 11 |
| [6. Restitution et démonstration](#section6) | 13 |
| [7. Gouvernance, RGPD et limites](#section7) | 15 |
| [8. Conclusion, contributions et références](#section8) | 17 |


</section>

<section class="paper" data-page="2">

# 1. Problématique et périmètre {#section1}

## 1.1 Le problème : une correspondance à risque

Un passager qui arrive à un hub aérien avec un vol entrant et repart avec un vol sortant rate sa correspondance si le vol sortant est parti, ou annulé, avant qu'il ait pu l'atteindre. Pour une équipe opérations, le problème est de repérer ces correspondances **avant** qu'elles soient ratées, pour proposer à temps une alternative. Le rapport décrit une plateforme qui estime, pour chaque correspondance, un risque de rater, signale les plus risquées et présente des vols alternatifs à un opérateur [R1].

Une **correspondance** est ici une paire reconstruite de deux vols de la même journée locale au hub : l'entrant arrive au hub, le sortant en repart, avec une escale prévue comprise entre 45 minutes (temps minimum de correspondance retenu pour tous les hubs) et 4 heures. La table BTS ne contient aucun itinéraire de passager : les paires sont reconstruites à partir des horaires des vols [R2].

## 1.2 La décision à l'instant T

La décision est prise à l'**instant T, le départ prévu du vol entrant**. À cet instant, le modèle ne doit voir que ce qui est déjà connu : les horaires prévus, la météo observée avant T, l'historique des vols et la rotation de l'avion, dans la limite de la disponibilité de chaque fait [R2][R4]. Les heures réelles du vol entrant et du vol sortant ne servent qu'à construire le label d'entraînement, jamais les variables d'entrée. Cette règle structure tout le projet : label (section 2), prévention de la fuite et protocole d'évaluation (section 4).

## 1.3 Le périmètre de la V1

| Dimension | Choix de la V1 |
| --- | --- |
| Période | année 2024 |
| Compagnies | American (AA), Delta (DL), United (UA), par code BTS `Reporting_Airline` |
| Hubs | 12 : ATL, DFW, ORD, DEN, CLT, EWR, SFO, LAX, MIA, IAH, DTW, PHX |
| Vols retenus | vols intérieurs américains sans escale dont l'origine ou la destination est l'un de ces hubs |
| Correspondance | paire entrant / sortant au même hub, MCT de 45 min, escale prévue de 45 min à 4 h |

Source : [R2][R5]. Les exploitants régionaux déclarés sous un autre code BTS sont hors périmètre, même s'ils volent sous une marque partenaire. Cette limite peut réduire la couverture des correspondances et des rotations [R3]. Le périmètre est versionné dans `config/perimeter.yaml` [R5].

## 1.4 La place de l'opérateur

La plateforme **propose, elle ne décide pas**. Une alerte est émise lorsque le score d'une correspondance atteint le seuil figé de 0,143. L'opérateur voit alors des vols alternatifs postérieurs sur la même route, marqués « disponibilité non vérifiée » : les sources ne contiennent aucune donnée de places. Le bouton « Proposer à l'opérateur » n'écrit rien et n'exécute aucun changement de réservation, et les correspondances sur billets séparés sont signalées « non protégées » [R6][R7]. Les passagers de la démonstration sont fictifs ; les données réelles ne contiennent aucune donnée personnelle [R6].

## 1.5 Une simulation par rejeu

Le sujet exige un traitement en flux. Aucun flux réel n'est disponible : la démonstration **rejoue l'historique** de 2024 dans Kafka, à vitesse accélérée, pour exercer le chemin streaming (scoring et alertes) comme s'il était en production. C'est une **simulation par rejeu**, pas un flux réel : les événements arrivant au-delà du watermark de 5 minutes peuvent être écartés, et les chiffres du rejeu (fenêtre du 1er juillet 2024) décrivent une autre population que ceux de la validation d'octobre 2024 [R1][R4][R7]. Les sections suivantes détaillent les données (section 2), l'architecture et la recette (section 3), le modèle et son évaluation (sections 4 et 5), puis la restitution et la gouvernance (sections 6 et 7).

</section>

<section class="paper" data-page="3">

# 2. Sources, qualité et label {#section2}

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

</section>

<section class="paper" data-page="4">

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

</section>

<section class="paper" data-page="5">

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

</section>

<section class="paper" data-page="6">

# 3. Architecture Lambda et recette {#section3}

## 3.1 Deux chemins, un module de features, une réconciliation en Gold

L'architecture suit le patron Lambda demandé par le cahier des charges : un chemin **batch** qui reconstruit et entraîne sur tout l'historique, un chemin **streaming** qui score les correspondances au fil d'un rejeu, et un calcul de variables **partagé** entre les deux [R1][R4].

**F1 · Flux de données de la plateforme (figure de conception, aucune valeur mesurée)**

![F1. Flux batch, streaming et restitution](figures/f1-flux.svg){width=100%}

*Lecture : chaque rangée suit un chemin de gauche à droite. L’application opérateur lit l’extrait figé du rejeu. Le même module `compute_connection_features` produit les variables de Gold (batch) et celles du scoring en flux [R4][R13]. Sources : [R1], [R4], [R12], [R13].*

- **Batch.** Les vols BTS et la météo METAR passent par Bronze, Silver (section 2) puis Gold, qui contient une ligne par correspondance labellisée ou non, avec 36 colonnes, partitionnée par année et mois UTC de T puis par hub [R3][R10]. Spark SQL en tire un cube d'agrégats (`src/analytics/cube_queries.sql`) et le GBT de Spark MLlib est entraîné sur les mois d'entraînement [R10].
- **Streaming.** Un producteur rejoue dans le topic Kafka `vols` les départs prévus d'une fenêtre de l'historique, ordonnés par instant de départ prévu, à vitesse accélérée (60 × dans la fenêtre de référence). Le message ne contient que des horaires **prévus** : heures réelles, météo et historiques restent hors du message. Un job Spark Structured Streaming score chaque correspondance dont le vol est l'entrant, avec le modèle v1 du registre MLflow, puis un second job écrit les alertes dans Gold avant de les publier dans le topic `alertes` [R4].
- **Réconciliation.** Les deux chemins se rejoignent dans Gold : les features calculées en flux, pour le même instant de décision, doivent être identiques à celles du batch. Un test de parité compare les deux sur une fenêtre figée du 1er juillet 2024 (12 h 00 inclus à 12 h 05 exclu UTC, 98 départs, 5 546 lignes, 31 colonnes) et **exige zéro écart** ; ses résultats sont présentés en section 4 [R4].
- **Orchestration.** Le DAG Airflow `vols_batch`, déclenché à la main, enchaîne `bronze`, `silver`, le contrôle de qualité Silver, `gold`, `gold_quality`, `cube`, `train_gbt` puis `model_ready`, avec une parité optionnelle, une tâche à la fois [R4][R12].

</section>

<section class="paper" data-page="7">

## 3.2 Le rejeu : ce qui est simulé et ce qui est garanti

Le rejeu **simule** un flux : les départs sont ceux de 2024, rejoués plus vite que le temps réel. Le watermark, en temps événementiel UTC, est à cinq minutes derrière le départ prévu le plus avancé observé ; les événements au-delà peuvent être écartés et comptés [R4]. Malgré les pannes (complication 7), il ne doit y avoir ni perte ni doublon :

- les scores sont écrits dans Delta avec l'identité de la requête et le numéro de micro-batch comme identifiant de transaction : un micro-batch rejoué est ignoré ;
- les alertes sont écrites dans Gold, puis publiées dans Kafka avec un journal compacté `alertes-publication` : la reprise republie ce qui manque sans émettre deux fois ce qui l'a été ;
- le test de reprise coupe les consommateurs avant la validation Spark, arrête le broker entre Delta et Kafka, puis compare le run repris à un témoin. Il attend 98 départs, 5 546 scores, 1 041 alertes Delta et 1 041 messages Kafka, sans perte ni doublon [R4].

## 3.3 Les splits de Gold

Le calendrier de validation est temporel et fixé en configuration : entraînement de janvier à septembre 2024, validation en octobre, test en novembre et décembre [R10].

| Split | Mois UTC de T | Paires |
| --- | --- | ---: |
| Entraînement | 1 à 9 | 68 527 089 |
| Validation | 10 | 8 464 164 |
| Test | 11 et 12 | 14 723 594 |
| **Gold complète** | | **91 714 847** |

Sur les 91 716 902 paires de Silver, 2 055 sont exclues de Gold : leur T tombe le 1er janvier 2025 en UTC, et un split fondé sur le seul numéro de mois les aurait placées dans l'entraînement, après la période de test [R3]. `src/ml/check_gold.py` arrête le pipeline si le schéma, le total, un split, les mois d'un split ou l'année de T s'écartent de ces valeurs [R10]. Le **jeu de test** ne sert ni à l'entraînement ni au réglage du seuil (section 4).

## 3.4 Recette batch complète et démonstration : deux exécutions distinctes

**Recette batch complète** : un run complet de `vols_batch` a été exécuté chez B, sous WSL, avec les données sur le disque Windows D:, puis co-signé par C. Il a nécessité deux essais pour `gold_quality` et `train_gbt` et une relance de `model_ready` seul après correctif [R11][R12].

**T2 · Recette batch complète, run `review_05a262f_full_youssef_20261210_185516` (statut Success)**

| Tâche | Durée | Remarque |
| --- | ---: | --- |
| `bronze` | 19 min 19 s | périmètre de mesure différent de celui de la section 2.2 |
| `silver` | 46 min 20 s | |
| `gold` | 2 h 19 | |
| `gold_quality` | 1 h 04 | second essai |
| `cube` | 45 min 39 s | |
| `train_gbt` | 11 h 12 | second essai |
| `model_ready` | 5,3 s | relance seule après correctif |

*Lecture : durées de l'exécution documentée, non nominales, à ne pas additionner (deux tâches sont des seconds essais). Le run MLflow de la recette est `42883f64…` (seuil 0,144, `test_evaluated=false`) ; il est **distinct du run gelé** `2030ee9f…` (seuil 0,143), seul à porter les résultats des sections 4 et 5. Source : commentaire de B sur la PR #47 [R11] ; journaux Airflow bruts non relus.*

**Recette streaming et démonstration** : la chaîne rejeu → scoring → alertes a aussi tourné sur le run complet : 1 041 messages lus en `read_committed` sur `alertes` pour 1 041 lignes Delta, et un offset de 1 057 (1 041 messages et 16 marqueurs de transaction), qui mesure l'activité du topic et non un nombre d'alertes [R8]. Le scoring en flux **n'a pas tenu le rythme** du déclencheur de 10 s : un lot a pris 375 s pour 98 départs, cause non analysée [R8]. La démonstration utilise donc `--available-now`. La répétition de bout en bout du 15 décembre 2026 a duré **739 s avec les comptages de contrôle et 660 s sans** (étapes 1, 2, 3, 4 et 6 ; l'étape 5, Superset, n'est pas chronométrée), dont 510 s pour le scoring et les alertes, exécutés dans l'image `vols-airflow` [R7].

La démonstration (environ 11 à 12 minutes) et la recette (plusieurs heures) répondent à deux questions différentes : la première montre le parcours de bout en bout sur un rejeu de cinq minutes, la seconde établit que le pipeline batch s'exécute de bout en bout sur la Gold complète.

</section>

<section class="paper" data-page="8">

# 4. Modèle et protocole d’évaluation {#section4}

## 4.1 Prédire à l’instant de décision

L’unité prédite est une paire composée d’un vol entrant et d’un vol sortant. Le score estime le risque de manquer la correspondance pour une paire admissible. Le système le calcule à l’heure de départ **prévue** du vol entrant, notée *T* et exprimée en UTC. À cet instant, les horaires publiés permettent déjà de calculer la marge prévue : durée d’escale prévue moins le minimum de correspondance. La cible `missed` est établie séparément, à partir du résultat observé, pour les paires qui peuvent être labellisées. [R15][R16]

### Variables d’entrée et prévention des fuites

Les 29 variables versionnées couvrent les horaires, les aéroports et compagnies, la marge de correspondance, la rotation de l’avion, la météo et les historiques. Les variables de rotation mobilisent les informations effectivement disponibles avant *T*. Les dates réelles et les causes de retard du vol entrant étudié, l’escale réelle, `missed` et le split sont exclus des entrées. Le modèle utilise la liste blanche déclarée dans `feature_set.py`, contrôlée par le test anti-fuite. [R15]

Les agrégats historiques portent sur les 30 dates civiles complètes qui précèdent le jour de *T*, avec un contrôle supplémentaire de disponibilité strictement avant *T*. La jointure météo utilise un METAR observé avant *T*, avec un âge maximal de 90 minutes. L’heure observée d’un évènement et l’heure à laquelle l’information devient disponible doivent être distinguées, notamment pour les statuts d’annulation. L’affectation finale BTS de l’avion à un tronçon reste une limite de la V1, car elle peut refléter une réaffectation connue après *T*. [R17]

</section>

<section class="paper" data-page="9">

## 4.2 Découpage temporel

Le découpage suit le mois UTC de *T*. Janvier à septembre servent à ajuster le pipeline. Octobre sert à choisir le seuil et à estimer la performance de validation hors entraînement. Novembre et décembre sont réservés à l’évaluation finale avec le seuil déjà gelé. Cette chronologie reproduit le sens d’utilisation du modèle, qui apprend à partir de périodes antérieures à celles où il est évalué. Les effectifs de la frise sont des volumes de paires Gold, avant exclusion des paires non labellisées pour l’entraînement et les métriques. [R18]

![Figure F2. Frise des splits Gold 2024 par mois UTC de décision](figures/f2-splits-gold.svg)

*Figure F2 — Découpage temporel de 91 714 847 paires Gold. Les longueurs représentent le nombre de mois, et les effectifs indiquent les paires de chaque split. Source : contrôle Gold publié dans le protocole d’entraînement [R18].*

Les notes d’entraînement retracent une première consultation du test lors d’un run court de relecture. Ses résultats ne sont pas utilisés dans ce rapport. Le run complet gelé a constitué la seconde et dernière consultation. Le scoring batch ultérieur de #59 a élagué les partitions de novembre et décembre dès la lecture et a porté sur les seuls scores d’octobre [R18, R21]. Les résultats publiés du run gelé sont repris en section 5.

</section>

<section class="paper" data-page="10">

## 4.3 GBT, classes déséquilibrées et seuil

Le pipeline Spark MLlib indexe les catégories (`StringIndexer`), impute les valeurs numériques manquantes par la médiane (`Imputer`), assemble le vecteur d’entrée (`VectorAssembler`) puis applique un `GBTClassifier`. Sur l’entraînement, la classe positive reçoit le poids *w*, égal au rapport négatifs/positifs. Pour le score présenté, la correction des cotes ramène la sortie *q* du classifieur à `p = q / (q + w × (1 − q))`. Le poids et le seuil sont conservés dans MLflow pour être réutilisés au chargement du modèle. [R18]

Le taux Silver de **7,2557 %** (6 565 693 paires positives sur 90 490 305 paires labellisées, **toutes périodes 2024**, mois de test inclus) situe le déséquilibre global du corpus. La baseline prédit toujours la classe négative. Son rappel nul montre pourquoi une décision sur les correspondances à risque doit être évaluée avec la précision, le rappel et la PR-AUC. [R16][R18]

Sur la validation, le seuil maximise le rappel parmi les seuils où la précision atteint au moins 30 %. Le seuil **0,143** est associé au modèle `correspondance-manquee-gbt` v1 et au run MLflow **`2030ee9f0c6c4d3d947d617a0e256c92`**. Le gel est enregistré avant l’évaluation finale. [R18][R20]

## 4.4 Parité entre batch et streaming

Les deux chemins calculent leurs variables via le même module `compute_connection_features`. Pour contrôler les entrées du classifieur, le test capture les features du scoring streaming avant l’inférence, puis les compare au batch et à Gold sur des snapshots figés, avec les mêmes clés, schémas, valeurs et absences. Le test limite ainsi la preuve de parité à un périmètre reproductible. [R17][R19]

**Tableau T3 — Contrôle de parité avant inférence sur le rejeu figé du 1er juillet 2024, fenêtre nominale [12 h 00, 12 h 05[ UTC.** [R19]

| Élément | Périmètre ou résultat |
| --- | --- |
| Snapshots épinglés | Silver vols et correspondances v0, Gold features v3 |
| Rejeu et comparaison | 98 événements Kafka, 5 546 lignes et 31 colonnes comparées |
| Critère de réussite | Zéro écart attendu sur les features |
| Résultat publié sur ce rejeu | Zéro différence, d’après le compte rendu de #38 |

</section>

<section class="paper" data-page="11">

# 5. Résultats, niveaux de risque et coût {#section5}

## 5.1 Résultats du run gelé

Les métriques ci-dessous reposent sur les paires labellisées du modèle v1 du run gelé `2030ee9f`. La précision mesure la part d’alertes qui correspondent à une paire effectivement ratée. Le rappel mesure la part des correspondances ratées qui ont déclenché une alerte. La PR-AUC résume le compromis précision–rappel sur les différents seuils. [R18][R20]

**Tableau T4 — Métriques publiées du run `2030ee9f`.** Les décisions du GBT utilisent le seuil gelé 0,143. Les résultats sont repris de la publication de référence [R20].

| Indicateur | Validation, octobre 2024 | Test, novembre–décembre 2024 |
| --- | ---: | ---: |
| PR-AUC du GBT | 0,3528 | 0,4104 |
| Précision | 30,03 % | 31,89 % |
| Rappel | 48,20 % | 55,41 % |
| F1 | 0,3701 | 0,4048 |
| PR-AUC de la baseline « toujours négatif » | 0,0462 | 0,0578 |

Le point retenu franchit la contrainte de précision sur la validation et détecte environ la moitié des correspondances ratées. La matrice de validation publiée par B compte **187 136 vrais positifs**, **435 963 faux positifs**, **201 098 faux négatifs** et **7 579 008 vrais négatifs**, soit **8 403 205 paires labellisées**. La publication synthétique [R20] ne donne pas les comptes de la matrice du test. Ce chapitre reprend uniquement les métriques de test déjà publiées, sans nouveau calcul ni re-scoring. [R21][R22]

Le run Airflow de recette `42883f64` a obtenu un seuil de **0,144**. Les résultats du tableau T4 et le coût de la section 5.2 sont ceux du run gelé `2030ee9f`, au seuil de **0,143**. [R20][R23]

</section>

<section class="paper" data-page="12">

## 5.2 Niveaux de risque et coût relatif

Le seuil d’alerte définit le niveau élevé. La borne **0,07** sert à subdiviser les autres scores pour leur présentation à l’opérateur. Elle a été fixée par convention. Les parts ci-dessous utilisent toutes les paires scorées d’octobre. Les métriques de classification et le coût utilisent les paires labellisées. [R21][R22]

**Tableau T5 — Niveaux de risque et coût relatif sur la validation d’octobre 2024.** Scoring batch #59 et comptes publiés pour Superset [R21, R22].

| Niveau ou mesure | Règle | Résultat sur octobre 2024 |
| --- | --- | ---: |
| Élevé | Score ≥ 0,143 | 668 860 paires (7,90 %) |
| Moyen | 0,07 ≤ score < 0,143 | 664 256 paires (7,85 %) |
| Faible | Score < 0,07 | 7 131 048 paires (84,25 %) |
| Coût relatif | 435 963 FP × 1 + 201 098 FN × 6 | 1 642 551 unités relatives |

Un niveau faible laisse subsister un risque de correspondance ratée. Le coût présente une **hypothèse post-hoc** où un faux négatif pèse six fois un faux positif. Il illustre un arbitrage métier en unités relatives. La règle de sélection du seuil reste celle décrite en section 4.3. Les parts utilisées dans le panneau prédictif Superset décrivent la validation d’octobre. L’application opérateur montre un extrait du rejeu du 1er juillet 2024. [R21][R22][R24]

## 5.3 Importances globales

La rotation de l’avion arrive en tête des familles d’importance, suivie de la catégorie « Autres », de la marge de correspondance, de la météo et de l’historique de la route. Ces parts proviennent du regroupement des importances des variables du GBT v1. Elles décrivent le modèle sur l’ensemble des arbres. L’écran de détail présente séparément les valeurs de la paire à l’instant de décision. [R25]

![Figure F3. Importance globale du modèle v1 par famille](figures/f3-importance-globale.svg)

*Figure F3 — Importance globale du modèle v1 par famille, en pourcentage des importances regroupées. Source : export versionné du GBT v1, run `2030ee9f` [R25].*

</section>

<section class="paper" data-page="13">

# 6. Restitution et démonstration {#section6}

La plateforme restitue ses résultats par quatre canaux : des tableaux de bord **Superset** sur la validation du modèle, un tableau **Grafana** sur le flux de démonstration, une **API de lecture** et une **application opérateur** à trois vues. Ces canaux ne décrivent pas la même population. Superset lit les scores d'**octobre 2024** (validation, 8 464 164 paires scorées). L'application opérateur et Grafana lisent le **rejeu du 1er juillet 2024** (fenêtre nominale [12 h 00, 12 h 05[ UTC, 98 départs, 5 546 correspondances scorées). Un chiffre de l'un ne se lit donc pas dans l'autre [R26][R27].

## 6.1 Superset : la validation d'octobre 2024

Le tableau de bord Superset est provisionné par un script versionné (`docker/superset/provision.py`, rejouable sans doublon) à partir de tables de service Postgres [R26]. Il présente cinq panneaux métier.

**Panneaux Superset et ce qu'ils affichent (validation d'octobre 2024, seuil 0,143, run gelé `2030ee9f`)**

| Panneau | Table ou source | Contenu | Réserve |
| --- | --- | --- | --- |
| Part prédite par hub | `daily_hub_levels` | part des paires par niveau (élevé ≥ 0,143 ; moyen de 0,07 inclus à 0,143 exclu ; faible < 0,07) et par hub | scores d'octobre uniquement, test non scoré |
| Précision et rappel | `config/model_validation_v1.json` | **30,03 %** et **48,20 %** au seuil 0,143 | mesurés sur la validation, jamais sur le test |
| Coût relatif | `model_cost_validation` | 435 963 faux positifs × 1 + 201 098 faux négatifs × 6 = **1 642 551** unités relatives | hypothèse posée après coup, elle ne justifie pas le seuil ; aucun coût en euros |
| Délai alerte / arrivée | aucune | « non mesurable aujourd'hui » | le schéma des alertes n'a pas d'instant d'émission ; `emitted_at` en UTC est proposé |
| Alternatives | application opérateur | renvoi vers l'application | disponibilité non vérifiée |

Sources : [R26][R28]. Sur les 8 464 164 paires scorées, 7,90 % sont de niveau élevé, 7,85 % moyen et 84,25 % faible [R28]. Un niveau **faible** ne veut pas dire « sûr » : la matrice de validation compte 201 098 faux négatifs, soit des correspondances ratées que le modèle n'a pas signalées. Un graphique distinct, le taux observé `daily_hub_risk`, est un agrégat calculé sur la Gold et ne dépend pas du modèle [R26].

![Taux observé sur toutes les périodes 2024](figures/f4a-taux.jpg){.capture}
![Part en risque élevé par hub sur la validation](figures/f4a-validation.jpg){.capture}

*Figure F4a - Captures de B du 16 décembre, Superset sur volume neuf. Taux total observé 7,26 % des paires labellisées, toutes périodes 2024, dans daily_hub_risk. Le risque prédit par hub porte exclusivement sur octobre 2024, dans daily_hub_levels [R26][R28].*

</section>

<section class="paper" data-page="14">

## 6.2 Grafana : le flux de démonstration

Le tableau « Vols – flux de démonstration » suit le rejeu : état du broker Kafka (1), nombre de messages du topic `vols` (98) et du topic `alertes`, et état du job Spark de scoring [R29]. L'offset du topic `alertes` vaut **1 057**, soit 1 041 messages et 16 marqueurs de transaction : l'offset mesure l'activité du topic, pas un nombre d'alertes. Le nombre d'alertes est celui de la table Delta (1 041), recoupé par 1 041 messages lus en `read_committed` [R29].

Deux limites sont connues et non corrigées. Les couleurs du tableau n'ont pas été retouchées : certains panneaux gardent les couleurs par défaut, sans lien avec le niveau de risque [R32]. Le scoring continu sur la Gold complète est lent : environ 0,25 ligne par seconde, des lots de 320 à 375 s contre un déclencheur de 10 s, cause non analysée [R29].

![Grafana après le rejeu](figures/f4b-grafana.jpg){.capture}

*Figure F4b - Capture de B, Grafana après le rejeu du 1er juillet 2024. Couleurs par défaut, sans lien avec le niveau de risque. L’offset 1 057 comprend 16 marqueurs de transaction. Le panneau Spark sans données correspond au mode available-now [R29][R32].*

## 6.3 L'API de lecture et l'application opérateur

L'API de lecture est en lecture seule : elle n'écrit jamais dans le lakehouse et ne charge jamais le modèle. Elle sert un **extrait figé du rejeu** (six tables, environ 750 Ko, rangé hors Git) : 5 546 correspondances scorées, 12 hubs, instants de décision de 12 h 00 à 12 h 03 UTC [R27][R30].

L'application opérateur présente trois vues, avec un bandeau permanent « Démonstration - flux rejoué à partir de données historiques, passagers fictifs ». Aucun passager n'est représenté : l'application montre des correspondances (vols, marge, score), jamais des personnes [R30].

- **Liste des correspondances.** Triées par probabilité estimée de correspondance manquée, avec les niveaux **élevé** (1 041), **moyen** (801) et **faible** (3 704), toujours indiqués par un libellé, une icône et une couleur. Le seuil d'alerte (0,143) et les mesures de validation (30,03 % et 48,20 %, octobre 2024) sont rappelés sur la page.
- **Détail d'une correspondance.** Probabilité estimée, valeurs connues à l'instant de décision (regroupées en cinq familles et présentées comme des valeurs, non comme des contributions du modèle), importance globale du modèle par famille, et suggestions à valider par un opérateur. Chaque suggestion porte la mention « **disponibilité non vérifiée** » et le bouton s'appelle « Proposer à l'opérateur » : l'application recommande, elle ne réserve rien.
- **Aéroports.** Pour chacun des hubs, le nombre de correspondances par niveau et la part estimée en risque élevé, avec un lien vers la liste filtrée.

Les alternatives sont les vols postérieurs sur la même route, triés par heure de départ prévue. Dans l'extrait, elles vont du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC : ce ne sont pas tous des vols du même jour, et l'écran le dit [R30][R31].

![Détail opérateur et alternatives parfois le lendemain](figures/f4c-detail.jpg){.capture}

*Figure F4c - Détail opérateur sur le rejeu du 1er juillet 2024. Application de C, capture réalisée par A sur main à `0b12e95` avec cet extrait figé, dans une fenêtre de 1 280 px de large cadrée sur la vue détail. Capture non versionnée à la prise de vue. Les alternatives peuvent être proposées le lendemain et leur disponibilité reste non vérifiée [R30][R31]. *

</section>

<section class="paper" data-page="15">

## 6.4 La démonstration chronométrée

La démonstration suit un script en six étapes (démarrage Compose, rejeu, scoring et alertes, Grafana, Superset, application opérateur), chacune avec sa commande, son résultat attendu et sa limite [R32]. Elle a été répétée de bout en bout par B le 15 décembre 2026 (16 CPU, 20 Go de RAM côté WSL2, Docker 29.2.1, SHA `116f3fc`) [R32].

**T6 · Chrono des six étapes (répétition du 15 décembre 2026)**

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

# 7. Gouvernance, RGPD et limites {#section7}

## 7.1 Données réelles utilisées

Le projet n'utilise que deux sources publiques : les statistiques de ponctualité du Bureau of Transportation Statistics et les observations METAR de l'Iowa Environmental Mesonet. Une ligne décrit un vol ou un rapport météo. **Aucune donnée personnelle** n'est présente : ni passager, ni nom, ni billet, ni contact. L'immatriculation `Tail_Number` désigne un avion, pas une personne [R33].

Les données sont stockées localement : lakehouse sous `data/` (Bronze, Silver, Gold en Delta), exclu de Git, et base Postgres locale pour les agrégats de Superset. L'application opérateur lit un **extrait figé** du rejeu du 1er juillet 2024, monté en lecture seule et rangé hors Git [R33].

**T7 · Conservation (décidée par A le 14 décembre 2026)**

| Donnée | Durée de conservation |
| --- | --- |
| Bronze, Silver, Gold | jusqu'à la soutenance, puis suppression du dossier `data/` des postes |
| Sorties Kafka | durée de rétention par défaut du broker ; volumes Docker supprimés par `docker compose down -v` |
| Postgres de service | même règle que Gold |

</section>

<section class="paper" data-page="16">

## 7.2 Données synthétisées pour la démonstration

L'application opérateur ne représente **aucun passager** : elle montre des correspondances (vols, marge, score), jamais des personnes. Un bandeau permanent rappelle que le flux est rejoué à partir de données historiques et que les passagers sont fictifs, par exactitude et par précaution, car aucun passager fictif n'existe aujourd'hui. Si des passagers fictifs étaient ajoutés, ils seraient générés par script à graine fixe, pseudonymisés, stockés à part des données réelles et signalés comme fictifs dans l'interface [R33].

## 7.3 Si le système était réel

Ce paragraphe est une réflexion, pas du code. Un système réel traiterait des données personnelles que ce projet n'utilise pas : identité, dossier passager (PNR), coordonnées, statut du billet.

- **Minimisation** : seul le nécessaire à la décision (identifiant de réservation pseudonymisé, vols, correspondance), sans contact dans le moteur de scoring.
- **Base légale** : exécution du contrat de transport pour informer et réacheminer ; intérêt légitime de la compagnie pour la planification. Un profilage à effet juridique ou similaire exigerait une analyse spécifique.
- **Droits** : information, accès, rectification, effacement, opposition. Le score est une aide à la décision, pas une décision automatisée : un humain valide chaque proposition.
- **Accès restreint** : rôles par fonction, journalisation, chiffrement au repos et en transit, analyse d'impact (AIPD) avant mise en production.
- **Durée** : alertes et scores conservés le temps de l'exploitation du vol, puis agrégés ou supprimés [R33].

## 7.4 Sécurité de base et balayage du dépôt

Aucun secret n'est suivi par Git : les mots de passe passent par des variables d'environnement, avec `.env.example` comme modèle. Superset, Grafana et la base de service ne sont publiés que sur `127.0.0.1`. Quatre **valeurs locales de démonstration** restent en littéral dans `docker-compose.yml`, comme valeur par défaut d'une variable : le mot de passe administrateur de Grafana (`admin`), celui de Superset (`admin`), la clé secrète de démonstration de Superset et le mot de passe de la base de service (`vols`). A l'a décidé le 15 décembre 2026 et l'a confirmé pour ces quatre valeurs ; elles ne conviendraient pas à un déploiement réel [R33].

Un balayage du dépôt (secrets, données personnelles, fichiers lourds) a été rejoué sur `main` au commit `22db143` (163 fichiers suivis) : aucune clé, aucune donnée personnelle, aucune donnée lourde, aucun fichier `.env` suivi. Ce résultat vaut pour ce commit ; il est à rejouer sur la tête finale du dépôt avant la remise [R34].

## 7.5 Recommander sans exécuter (complication 8)

Les sources ne contiennent **ni places disponibles ni droit du passager à être réacheminé**. Le système recommande, il n'exécute pas :

- les alternatives sont des vols postérieurs sur la même route, marqués « **disponibilité non vérifiée** » (l'API renvoie toujours `availability_verified: false`) ;
- les correspondances sur billets séparés sont signalées « non protégées » ;
- le bouton s'appelle « Proposer à l'opérateur » et ne réserve rien ;
- le score est une probabilité estimée, jamais une certitude, et la suggestion est à valider par un humain [R33][R30].

</section>

<section class="paper" data-page="17">

## 7.6 Registre des limites

**T8 · Limites connues et leur effet sur la lecture des résultats**

| Limite | Effet | Source |
| --- | --- | --- |
| Simulation par rejeu : 1er juillet 2024, [12 h 00, 12 h 05[ UTC, accélération 60 × (`--speed 60`), watermark de 5 minutes, 98 départs | ce n'est pas un flux réel ; une fenêtre de cinq minutes ne représente pas une journée d'exploitation | [R32][R33][R35] |
| Populations distinctes : Superset = validation d'octobre 2024 (8 464 164 paires) ; application = rejeu du 1er juillet 2024 (5 546 correspondances) | un chiffre de l'un ne se lit pas dans l'autre ; ces restitutions excluent les scores du test (novembre–décembre) | [R28][R33] |
| Disponibilité des sièges inconnue | alternatives non vérifiées ; le système propose, l'opérateur décide | [R33] |
| Délai alerte / arrivée non mesurable | aucun chiffre ; le schéma n'a pas d'instant d'émission (`emitted_at` proposé) | [R28] |
| Coût 435 963 × 1 + 201 098 × 6 = 1 642 551 | hypothèse post-hoc en unités relatives ; ne justifie pas le seuil ; aucun coût en euros | [R28] |
| Niveau « faible » | ne veut pas dire « sûr » : 36 % des correspondances ratées de la validation tombent en faible | [R28] |
| Scoring continu sur la Gold complète | environ 0,25 ligne/s, lots de 320 à 375 s contre 10 s de déclencheur ; cause non analysée | [R29] |
| Affectation finale BTS de l'avion | peut refléter une réaffectation connue après T | [R35] |

Sont **non vérifiés** à ce jour : le rendu sous Firefox, la route à risque moyen (jaune) de l'application, un run complet Kafka et Spark sur une machine unique, et le comportement de Grafana sur un rejeu long.

# 8. Conclusion et contributions {#section8}

La plateforme rapproche les horaires, les historiques et la météo pour estimer le risque de correspondance manquée. Le prototype relie la recette batch, le rejeu simulé et les écrans. Les preuves portent sur leurs périmètres documentés. L’opérateur garde la décision. [R18][R20][R32][R33]

| Membre | Contributions et preuves GitHub |
| --- | --- |
| A · Yassine | Ingestion et lakehouse, plan du rapport et sections modèle. [#16](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/16), [#23](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/23), [#69](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/69), [#73](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/73). |
| B · Youssef | Analytics, modèle, scoring validation et recette. [#31](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/31), [#32](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/32), [#59](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/59), [#72](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/72). |
| C · Mehdi | Orchestration, restitution, gouvernance et interface. [#47](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/47), [#58](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/58), [#62](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/62), [#74](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/74). |


</section>

<section class="paper" data-page="18">

# Références

::: {.bibliography}

<span id="r1"></span>**R1** [Cahier des charges v2](../../CAHIER_DES_CHARGES.pdf) · §3 (architecture), §4 (périmètre), §5 (complications 1, 4, 5, 6, 7), §11.2

<span id="r2"></span>**R2** [docs/definition-correspondance.md](../definition-correspondance.md) · §1 à §4

<span id="r3"></span>**R3** [docs/conformite-cdc.md](../conformite-cdc.md) · phases 1 à 3 (volumes BTS 2024, couverture METAR, build Silver, Gold partie A)

<span id="r4"></span>**R4** [README.md](../../README.md) · Architecture Lambda, Rejouer les départs, Scoring du rejeu, Alertes du rejeu, Parité, Reprise du rejeu, DAG Airflow

<span id="r5"></span>**R5** [config/perimeter.yaml](../../config/perimeter.yaml) · fichier entier

<span id="r6"></span>**R6** [docs/gouvernance.md](../gouvernance.md) · §1 (données réelles utilisées), « Absence de données de disponibilité des sièges »

<span id="r7"></span>**R7** [docs/demo-46.md](../demo-46.md) · Relevé de la répétition (B, 15 décembre 2026)

<span id="r8"></span>**R8** [docs/monitoring.md](../monitoring.md) · Essai de recette sur la Gold complète (#49)

<span id="r9"></span>**R9** [docs/dictionnaire-silver.md](../dictionnaire-silver.md) · Vols, Correspondances, Contrôles et rejets

<span id="r10"></span>**R10** [docs/entrainement-ml.md](../entrainement-ml.md) (Vérification de Gold), [src/ml/check_gold.py](../../src/ml/check_gold.py), [src/ml/config.py](../../src/ml/config.py) · `SPLIT_MONTHS`, effectifs par split

<span id="r11"></span>**R11** [Relevé de la recette #47](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/47#issuecomment-7653268771) · relevé de la recette complète

<span id="r12"></span>**R12** [src/orchestration/dags/vols_batch.py](../../src/orchestration/dags/vols_batch.py) · graphe du DAG

<span id="r13"></span>**R13** [src/common/features.py](../../src/common/features.py), [docs/interface-features.md](../interface-features.md) · `compute_connection_features`

<span id="r14"></span>**R14** [tests/test_label.py](../../tests/test_label.py) · cas limites du label

<span id="r15"></span>**R15** [Features autorisées](../features-autorisees.md), [liste d’entrée du GBT](../../src/ml/feature_set.py) et [tests anti-fuite](../../tests/test_no_leakage.py)

<span id="r16"></span>**R16** Définition de la correspondance ([R2](#r2)) et [conformité CDC, build Silver](../conformite-cdc.md#phase-2--build-silver-33-et-complications-1-et-4)

<span id="r17"></span>**R17** Interface des features ([R13](#r13)) et module commun ([R13](#r13))

<span id="r18"></span>**R18** Entraînement GBT, MLflow et seuil ([R10](#r10))

<span id="r19"></span>**R19** [Manifeste de parité](../../config/parity.yaml), [test](../../tests/test_parity.py) et [résultat du rejeu #38](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/38)

<span id="r20"></span>**R20** [Publication des résultats du run gelé](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/30#issuecomment-7505068398), [seuil](../../config/thresholds.yaml) et [métriques de validation v1](../../config/model_validation_v1.json)

<span id="r21"></span>**R21** [Compte rendu du scoring de validation #59](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/59)

<span id="r22"></span>**R22** [Décisions et panneaux Superset](../superset.md) et [recette du coût #61](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/61)

<span id="r23"></span>**R23** Recette Airflow #47 ([R11](#r11))

<span id="r24"></span>**R24** Démo de bout en bout ([R7](#r7))

<span id="r25"></span>**R25** [Importances globales versionnées](../../config/model_importance_v1.json)

<span id="r26"></span>**R26** Superset : décisions et panneaux ([R22](#r22)) et [`docker/superset/provision.py`](../../docker/superset/provision.py)

<span id="r27"></span>**R27** [Gouvernance, limites de la simulation](../gouvernance.md#limites-de-la-simulation-par-rejeu)

<span id="r28"></span>**R28** [Dictionnaire Gold](../dictionnaire-gold.md), `config/model_validation_v1.json` ([R20](#r20)), décisions Superset ([R22](#r22)) et recette du coût #61 ([R22](#r22))

<span id="r29"></span>**R29** Monitoring ([R8](#r8))

<span id="r30"></span>**R30** [`frontend/src/`](../../frontend/src) et [`api/README.md`](../../api/README.md)

<span id="r31"></span>**R31** [Gouvernance, absence de données de disponibilité](../gouvernance.md#absence-de-données-de-disponibilité-des-sièges)

<span id="r32"></span>**R32** Script de démonstration ([R7](#r7)), sections « Relevé de la répétition (B, 15 décembre 2026) » et « Limites connues »

<span id="r33"></span>**R33** Gouvernance, RGPD et limites ([R6](#r6))

<span id="r34"></span>**R34** [Corps de la PR #62](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/62) et conformité CDC, phase 5 ([R3](#r3))

<span id="r35"></span>**R35** Gouvernance ([R6](#r6)), README, rejeu et watermark ([R4](#r4)), script de démonstration, étape 2 ([R7](#r7)) et monitoring ([R8](#r8))

:::

</section>

[R1]: #r1
[R2]: #r2
[R3]: #r3
[R4]: #r4
[R5]: #r5
[R6]: #r6
[R7]: #r7
[R8]: #r8
[R9]: #r9
[R10]: #r10
[R11]: #r11
[R12]: #r12
[R13]: #r13
[R14]: #r14
[R15]: #r15
[R16]: #r16
[R17]: #r17
[R18]: #r18
[R19]: #r19
[R20]: #r20
[R21]: #r21
[R22]: #r22
[R23]: #r23
[R24]: #r24
[R25]: #r25
[R26]: #r26
[R27]: #r27
[R28]: #r28
[R29]: #r29
[R30]: #r30
[R31]: #r31
[R32]: #r32
[R33]: #r33
[R34]: #r34
[R35]: #r35
