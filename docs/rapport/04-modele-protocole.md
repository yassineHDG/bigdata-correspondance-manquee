# 4. Modèle et protocole d’évaluation

## 4.1 Prédire à l’instant de décision

L’unité prédite est une paire composée d’un vol entrant et d’un vol sortant. Le score estime le risque de manquer la correspondance pour une paire admissible. Le système le calcule à l’heure de départ **prévue** du vol entrant, notée *T* et exprimée en UTC. À cet instant, les horaires publiés permettent déjà de calculer la marge prévue : durée d’escale prévue moins le minimum de correspondance. La cible `missed` est établie séparément, à partir du résultat observé, pour les paires qui peuvent être labellisées. [R15, R16](references-lot3.md)

### Variables d’entrée et prévention des fuites

Les 29 variables versionnées couvrent les horaires, les aéroports et compagnies, la marge de correspondance, la rotation de l’avion, la météo et les historiques. Les variables de rotation mobilisent les informations effectivement disponibles avant *T*. Les dates réelles et les causes de retard du vol entrant étudié, l’escale réelle, `missed` et le split sont exclus des entrées. Le modèle utilise la liste blanche déclarée dans `feature_set.py`, contrôlée par le test anti-fuite. [R15](references-lot3.md)

Les agrégats historiques portent sur les 30 dates civiles complètes qui précèdent le jour de *T*, avec un contrôle supplémentaire de disponibilité strictement avant *T*. La jointure météo utilise un METAR observé avant *T*, avec un âge maximal de 90 minutes. L’heure observée d’un évènement et l’heure à laquelle l’information devient disponible doivent être distinguées, notamment pour les statuts d’annulation. L’affectation finale BTS de l’avion à un tronçon reste une limite de la V1, car elle peut refléter une réaffectation connue après *T*. [R17](references-lot3.md)

## 4.2 Découpage temporel

Le découpage suit le mois UTC de *T*. Janvier à septembre servent à ajuster le pipeline. Octobre sert à choisir le seuil et à estimer la performance de validation hors entraînement. Novembre et décembre sont réservés à l’évaluation finale avec le seuil déjà gelé. Cette chronologie reproduit le sens d’utilisation du modèle, qui apprend à partir de périodes antérieures à celles où il est évalué. Les effectifs de la frise sont des volumes de paires Gold, avant exclusion des paires non labellisées pour l’entraînement et les métriques. [R18](references-lot3.md)

![Figure F2. Frise des splits Gold 2024 par mois UTC de décision](figures/f2-splits-gold.svg)

*Figure F2 — Découpage temporel de 91 714 847 paires Gold. Les longueurs représentent le nombre de mois, et les effectifs indiquent les paires de chaque split. Source : contrôle Gold publié dans le protocole d’entraînement [R18].*

Les notes d’entraînement retracent une première consultation du test lors d’un run court de relecture. Ses résultats ne sont pas utilisés dans ce rapport. Le run complet gelé a constitué la seconde et dernière consultation. Le scoring batch ultérieur de #59 a élagué les partitions de novembre et décembre dès la lecture et a porté sur les seuls scores d’octobre [R18, R21]. Les résultats publiés du run gelé sont repris en section 5.

## 4.3 GBT, classes déséquilibrées et seuil

Le pipeline Spark MLlib indexe les catégories (`StringIndexer`), impute les valeurs numériques manquantes par la médiane (`Imputer`), assemble le vecteur d’entrée (`VectorAssembler`) puis applique un `GBTClassifier`. Sur l’entraînement, la classe positive reçoit le poids *w*, égal au rapport négatifs/positifs. Pour le score présenté, la correction des cotes ramène la sortie *q* du classifieur à `p = q / (q + w × (1 − q))`. Le poids et le seuil sont conservés dans MLflow pour être réutilisés au chargement du modèle. [R18](references-lot3.md)

Le taux Silver de **7,2557 %** (6 565 693 paires positives sur 90 490 305 paires labellisées, **toutes périodes 2024**, mois de test inclus) situe le déséquilibre global du corpus. La baseline prédit toujours la classe négative. Son rappel nul montre pourquoi une décision sur les correspondances à risque doit être évaluée avec la précision, le rappel et la PR-AUC. [R16, R18](references-lot3.md)

Sur la validation, le seuil maximise le rappel parmi les seuils où la précision atteint au moins 30 %. Le seuil **0,143** est associé au modèle `correspondance-manquee-gbt` v1 et au run MLflow **`2030ee9f0c6c4d3d947d617a0e256c92`**. Le gel est enregistré avant l’évaluation finale. [R18, R20](references-lot3.md)

## 4.4 Parité entre batch et streaming

Les deux chemins calculent leurs variables via le même module `compute_connection_features`. Pour contrôler les entrées du classifieur, le test capture les features du scoring streaming avant l’inférence, puis les compare au batch et à Gold sur des snapshots figés, avec les mêmes clés, schémas, valeurs et absences. Le test limite ainsi la preuve de parité à un périmètre reproductible. [R17, R19](references-lot3.md)

**Tableau T3 — Contrôle de parité avant inférence sur le rejeu figé du 1er juillet 2024, fenêtre nominale [12 h 00, 12 h 05[ UTC.** [R19]

| Élément | Périmètre ou résultat |
| --- | --- |
| Snapshots épinglés | Silver vols et correspondances v0, Gold features v3 |
| Rejeu et comparaison | 98 événements Kafka, 5 546 lignes et 31 colonnes comparées |
| Critère de réussite | Zéro écart attendu sur les features |
| Résultat publié sur ce rejeu | Zéro différence, d’après le compte rendu de #38 |
