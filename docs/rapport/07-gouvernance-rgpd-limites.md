# 7. Gouvernance, RGPD et limites

*Lot 4 · rédaction C · cible : 2 pages. Références `[Rn]` : voir [references-lot4.md](references-lot4.md). Complications du CDC traitées : 8 (recommander sans exécuter) et 9 (RGPD).*

## 7.1 Données réelles utilisées

Le projet n'utilise que deux sources publiques : les statistiques de ponctualité du Bureau of Transportation Statistics et les observations METAR de l'Iowa Environmental Mesonet. Une ligne décrit un vol ou un rapport météo. **Aucune donnée personnelle** n'est présente : ni passager, ni nom, ni billet, ni contact. L'immatriculation `Tail_Number` désigne un avion, pas une personne [R33].

Les données sont stockées localement : lakehouse sous `data/` (Bronze, Silver, Gold en Delta), exclu de Git, et base Postgres locale pour les agrégats de Superset. L'application opérateur lit un **extrait figé** du rejeu du 1er juillet 2024, monté en lecture seule et rangé hors Git [R33].

**T8 · Conservation (décidée par A le 14 décembre 2026)**

| Donnée | Durée de conservation |
| --- | --- |
| Bronze, Silver, Gold | jusqu'à la soutenance, puis suppression du dossier `data/` des postes |
| Sorties Kafka | durée de rétention par défaut du broker ; volumes Docker supprimés par `docker compose down -v` |
| Postgres de service | même règle que Gold |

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

## 7.6 Registre des limites

**T9 · Limites connues et leur effet sur la lecture des résultats**

| Limite | Effet | Source |
| --- | --- | --- |
| Simulation par rejeu : 1er juillet 2024, [12 h 00, 12 h 05[ UTC, accélération 60 × (`--speed 60`), watermark de 5 minutes, 98 départs | ce n'est pas un flux réel ; une fenêtre de cinq minutes ne représente pas une journée d'exploitation | [R32][R33][R35] |
| Populations distinctes : Superset = validation d'octobre 2024 (8 464 164 paires) ; application = rejeu du 1er juillet 2024 (5 546 correspondances) | un chiffre de l'un ne se lit pas dans l'autre ; le test (novembre–décembre) n'est jamais scoré ni affiché | [R28][R33] |
| Disponibilité des sièges inconnue | alternatives non vérifiées ; le système propose, l'opérateur décide | [R33] |
| Délai alerte / arrivée non mesurable | aucun chiffre ; le schéma n'a pas d'instant d'émission (`emitted_at` proposé) | [R28] |
| Coût 435 963 × 1 + 201 098 × 6 = 1 642 551 | hypothèse post-hoc en unités relatives ; ne justifie pas le seuil ; aucun coût en euros | [R28] |
| Niveau « faible » | ne veut pas dire « sûr » : 36 % des correspondances ratées de la validation tombent en faible | [R28] |
| Scoring continu sur la Gold complète | environ 0,25 ligne/s, lots de 320 à 375 s contre 10 s de déclencheur ; cause non analysée | [R29] |
| Affectation finale BTS de l'avion | peut refléter une réaffectation connue après T | [R35] |

Sont **non vérifiés** à ce jour : le rendu sous Firefox, la route à risque moyen (jaune) de l'application, un run complet Kafka et Spark sur une machine unique, et le comportement de Grafana sur un rejeu long.
