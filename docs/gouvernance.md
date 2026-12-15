# Gouvernance, RGPD et limites de la démonstration

Chapitre du rapport (CDC §5, complications 7, 8 et 9). Les durées de conservation ont été tranchées par A le 14 décembre 2026.

## 1. Données réelles utilisées

- **Sources** : statistiques de ponctualité du Bureau of Transportation Statistics (BTS) et observations METAR de l'Iowa Environmental Mesonet (IEM). Les deux sont publiques.
- **Données personnelles** : aucune. Une ligne décrit un vol (date, compagnie, numéro de vol, aéroports, horaires, retards, immatriculation `Tail_Number`) ou un rapport météo. Aucun passager, aucun nom, aucun billet, aucun contact. L'immatriculation désigne un avion, pas une personne.
- **Stockage** : lakehouse local sous `data/` (Bronze, Silver, Gold en Delta), exclu de Git. Les agrégats pour Superset (`daily_hub_risk`, `risk_cube`, `daily_hub_levels`, `model_cost_validation`) sont dans une base Postgres locale. L'application opérateur lit un extrait figé du rejeu du 1er juillet 2024, hors de Git, monté en lecture seule.
- **Durées de conservation (décidées par A le 14 décembre 2026)** : Bronze, Silver et Gold jusqu'à la soutenance, puis suppression du dossier `data/` des postes. Sorties Kafka : durée de rétention par défaut du broker, volumes Docker supprimés avec `docker compose down -v`. Postgres de service : même règle que Gold.

## 2. Données synthétisées pour la démonstration

- Application opérateur (lot #44, sur `main`) : **aucun passager n'est représenté**. Elle montre des correspondances (vols, marge, score), jamais des personnes.
- Le bandeau « Démonstration - flux rejoué à partir de données historiques, passagers fictifs » reste affiché en permanence (`frontend/src/Banner.tsx`), par exactitude et par précaution. Aucun passager fictif n'existe pour l'instant : le bandeau le dit par précaution.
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
- Superset, Grafana et la base de service sont publiés sur `127.0.0.1` uniquement. Les valeurs par défaut littérales de `docker-compose.yml` sont des **valeurs locales de démonstration**, voir ci-dessous.
- Les interfaces sont protégées par mot de passe. L'API de lecture n'écrit jamais dans le lakehouse et ne charge jamais le modèle.
- **Valeurs locales de démonstration (décision de A, 15 décembre 2026).** Restent en littéral dans `docker-compose.yml`, comme valeur par défaut d'une variable d'environnement, et ne sont pas remplacées : le mot de passe administrateur de Grafana (`GRAFANA_ADMIN_PASSWORD`, défaut `admin`), celui de Superset (`SUPERSET_ADMIN_PASSWORD`, défaut `admin`), la clé secrète de Superset (`SUPERSET_SECRET_KEY`, défaut `local-demo-only-change-me-…`) et le mot de passe de la base de service (`SERVING_DB_PASSWORD`, défaut `vols`). Raison : les services sont publiés sur `127.0.0.1` uniquement, sur un poste de démonstration, sans donnée personnelle. Ces valeurs ne doivent jamais servir sur une instance partagée ou exposée : on définit alors les variables dans `.env` (ignoré par Git, modèle `.env.example`).
- Contrôle : un balayage du dépôt (secrets, données personnelles, données lourdes) a été rejoué le 15 décembre 2026 sur `main` au commit `22db143` (163 fichiers suivis) ; sa sortie est jointe à la PR #45. Il ne trouve aucune clé, aucune donnée personnelle, aucune donnée lourde ni fichier `.env` suivi. Les seules valeurs par défaut littérales sont celles ci-dessus. Les autres résultats sont des faux positifs : paramètres `token` de fonctions, adresse fictive `admin@example.com` et URL de base locale.

## Limites de la simulation par rejeu

- Le « temps réel » est un rejeu de départs historiques dans Kafka, à un facteur d'accélération configurable. Il ne faut jamais le présenter comme un flux réel (complication 7).
- Les événements en retard sont gérés par un watermark de 5 minutes documenté. Un événement au-delà est écarté.
- La fenêtre de démonstration est courte (1er juillet 2024, de 12 h 00 incluse à 12 h 05 exclue UTC, 98 départs, 5 546 scores, 1 041 alertes ; les instants de décision vont de 12 h 00 à 12 h 03). L'application opérateur lit un extrait figé de ce rejeu. Le débit mesuré du scoring complet est faible et reste à analyser avant toute exploitation (voir [monitoring](monitoring.md)).
- Les panneaux Superset de précision, de rappel, de coût et de part prédite viennent de la **validation d'octobre 2024 uniquement**. Le jeu de test n'est jamais scoré ni affiché. Le coût (faux positif × 1, faux négatif × 6) est une hypothèse de démonstration posée après coup : elle ne justifie pas le seuil.
- Le délai entre l'alerte et l'arrivée prévue n'est pas mesurable : le schéma des alertes n'a pas d'instant d'émission.
- Le modèle ne voit que l'information disponible à l'instant de décision `T`. L'affectation de l'avion à un tronçon est la valeur finale BTS : limite connue, rappelée dans le chapitre ML.

## Absence de données de disponibilité des sièges

Les sources ne contiennent ni places disponibles ni droit du passager à être réacheminé. Le système **recommande, il n'exécute pas** (complication 8). Vérifié sur `main` avec les écrans de #44 (`frontend/src/`) :

- les alternatives sont les vols postérieurs sur la même route, triés par heure de départ prévue, marqués « disponibilité non vérifiée » (l'API renvoie toujours `availability_verified: false`). Dans l'extrait du rejeu, ils vont du 1er juillet 14 h 20 au 2 juillet 6 h 59 UTC : ce ne sont pas tous des vols du même jour ;
- les correspondances sur billets séparés sont signalées « non protégées » ;
- le bouton s'appelle « Proposer à l'opérateur », jamais « Rebooker », et aucune réservation n'est faite ;
- le score est une probabilité estimée, calculée ; la suggestion est à valider par un humain. « Risque faible » ne signifie pas « sûr ».
