# 1. Problématique et périmètre

*Lot 2 · rédaction B · cible : 1 page. Références `[Rn]` : voir [references-lot2.md](references-lot2.md).*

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
