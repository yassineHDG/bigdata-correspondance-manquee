# Gouvernance, RGPD et limites de la démonstration

Chapitre du rapport (CDC §5, complications 7, 8 et 9). Les durées de conservation ont été tranchées par A le 14 décembre 2026.

## 1. Données réelles utilisées

- **Sources** : statistiques de ponctualité du Bureau of Transportation Statistics (BTS) et observations METAR de l'Iowa Environmental Mesonet (IEM). Les deux sont publiques.
- **Données personnelles** : aucune. Une ligne décrit un vol (date, compagnie, numéro de vol, aéroports, horaires, retards, immatriculation `Tail_Number`) ou un rapport météo. Aucun passager, aucun nom, aucun billet, aucun contact. L'immatriculation désigne un avion, pas une personne.
- **Stockage** : lakehouse local sous `data/` (Bronze, Silver, Gold en Delta), exclu de Git. Les agrégats pour Superset sont dans une base Postgres locale.
- **Durées de conservation (décidées par A le 14 décembre 2026)** : Bronze, Silver et Gold jusqu'à la soutenance, puis suppression du dossier `data/` des postes. Sorties Kafka : durée de rétention par défaut du broker, volumes Docker supprimés avec `docker compose down -v`. Postgres de service : même règle que Gold.

## 2. Données synthétisées pour la démonstration

- Exigence de la version 1 de l'application opérateur (lot #44, à vérifier avec ses écrans) : **ne représenter aucun passager**. Elle montrera des correspondances (vols, marge, score), jamais des personnes.
- Exigence d'interface, à vérifier avec #44 : le bandeau « Démonstration - flux rejoué à partir de données historiques, passagers fictifs » doit rester affiché en permanence, par exactitude et par précaution.
- Si des passagers fictifs sont ajoutés plus tard : génération par script avec graine fixe, identifiants pseudonymes, stockage séparé des données réelles, signalés comme fictifs dans l'interface, jamais joints aux tables réelles.

## 3. Si le système était réel

Réflexion, pas du code. Un système réel traiterait des données personnelles que ce projet n'utilise pas : identité, dossier passager (PNR), coordonnées de contact, statut du billet (billet unique ou billets séparés).

- **Minimisation** : seul le nécessaire à la décision (identifiant de réservation pseudonymisé, vols, correspondance). Pas de contact dans le moteur de scoring.
- **Base légale** : exécution du contrat de transport pour informer et réacheminer le passager ; intérêt légitime de la compagnie pour la planification opérationnelle. Un profilage qui produirait un effet juridique ou similaire sur le passager exigerait une analyse spécifique.
- **Droits** : information, accès, rectification, effacement, opposition. Le score est une aide à la décision d'un opérateur, pas une décision automatisée : un humain valide chaque proposition.
- **Accès restreint** : rôles par fonction, journalisation des accès, chiffrement au repos et en transit, analyse d'impact (AIPD) avant mise en production.
- **Durée** (décidée par A le 14 décembre 2026) : alertes et scores conservés le temps de l'exploitation du vol, puis agrégés ou supprimés.

## Sécurité de base

- Aucun secret dans Git : les mots de passe passent par des variables d'environnement, avec `.env.example` en modèle (`.env` est ignoré).
- Superset, Grafana et la base de service sont publiés sur `127.0.0.1` uniquement. Les valeurs par défaut (`admin`) sont réservées au poste local de démonstration et doivent être remplacées par des variables dès qu'une instance est partagée.
- Les interfaces sont protégées par mot de passe. L'API de lecture n'écrit jamais dans le lakehouse et ne charge jamais le modèle.
- Contrôle : un balayage du dépôt (secrets, données personnelles, données lourdes) a été exécuté le 14 décembre 2026 sur le commit `dd93215` de #53 (antérieur aux commits suivants, qui ne touchent que la documentation) ; sa sortie est jointe à la PR. Il n'a trouvé ni clé, ni donnée personnelle, ni donnée lourde. Il signale deux valeurs par défaut littérales dans `docker-compose.yml` : les mots de passe `admin` de Grafana et de Superset, et une clé secrète Superset de démonstration (`local-demo-only-change-me-…`). Elles sont réservées au poste local et à remplacer par les variables d'environnement avant tout partage. À refaire à la clôture de la phase, sur la tête finale.

## Limites de la simulation par rejeu

- Le « temps réel » est un rejeu de départs historiques dans Kafka, à un facteur d'accélération configurable. Il ne faut jamais le présenter comme un flux réel (complication 7).
- Les événements en retard sont gérés par un watermark de 5 minutes documenté. Un événement au-delà est écarté.
- La fenêtre de démonstration est courte (1er juillet 2024, 12 h 00 à 12 h 05 UTC, 98 départs, 5 546 scores, 1 041 alertes). Le débit mesuré du scoring complet est faible et reste à analyser avant toute exploitation (voir [monitoring](monitoring.md)).
- Le modèle ne voit que l'information disponible à l'instant de décision `T`. L'affectation de l'avion à un tronçon est la valeur finale BTS : limite connue, rappelée dans le chapitre ML.

## Absence de données de disponibilité des sièges

Les sources ne contiennent ni places disponibles ni droit du passager à être réacheminé. Le système **recommande, il n'exécute pas** (complication 8). Exigences d'interface à vérifier avec les écrans de #44, non fusionnés à la date de rédaction :

- les alternatives sont les vols postérieurs du même jour sur la même route, triés par heure, marqués « disponibilité non vérifiée » ;
- les correspondances sur billets séparés sont signalées « non protégées » ;
- le bouton s'appelle « Proposer à l'opérateur », jamais « Rebooker », et aucune réservation n'est faite ;
- le score est une probabilité estimée, calculée ; la suggestion est à valider par un humain. « Risque faible » ne signifie pas « sûr ».
