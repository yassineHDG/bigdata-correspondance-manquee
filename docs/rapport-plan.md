# Plan du rapport final — J’ai raté ma correspondance

Issue [#64](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/64) · Lot 1 · Proposition rédigée par A, soumise à la validation de B et C avant rédaction.

Le [CDC](../CAHIER_DES_CHARGES.pdf) fixe 15 à 20 pages pour le rapport technique (§11.2 et §12.1). Cible proposée : **18 pages**, couverture, sommaire et références compris. Les annexes sont facultatives. Le lot 5 vérifie la pagination du PDF final.

## Sommaire et répartition

| N° | Section et contenu attendu | Responsable | Pages |
| --- | --- | --- | ---: |
| 0 | Couverture et sommaire. Titre, équipe A/B/C, version et date du rapport. | Lot 5 · A avec B et C | 1 |
| 1 | Problématique et périmètre. Correspondance à risque, décision à l’instant T, périmètre 2024, place de l’opérateur et objectif de la simulation par rejeu. | Lot 2 · B | 1 |
| 2 | Sources, qualité et label. US DOT/BTS et IEM/METAR, filtres compagnies et hubs, contrôles Bronze/Silver, fuseaux et heure d’été, jointure météo en UTC, rotation, label à MCT de 45 min et cas limites. Complications 1, 4 et 6. | Lot 2 · B | 3 |
| 3 | Architecture Lambda et recette. Justifier les chemins batch et streaming, leur réconciliation en Gold, le cube Spark SQL, l’orchestration Airflow puis le rejeu Kafka, le watermark et les checkpoints. Distinguer recette batch complète et démonstration du rejeu. Complication 7 et architecture de la complication 5. | Lot 2 · B | 2 |
| 4 | Modèle et protocole d’évaluation. Features connues à T, prévention de la fuite, parité batch/streaming, découpage temporel, déséquilibre et baseline, GBT v1, calibration, règle de gel du seuil. Complications 2, 3 et preuve de la complication 5. | Lot 3 · A | 3 |
| 5 | Résultats, niveaux de risque et coût. Validation et test dans des colonnes distinctes, PR-AUC, précision, rappel, F1, baseline, matrice de confusion si elle est déjà publiée. Présenter les bornes 0,07 et 0,143, l’hypothèse de coût et les importances globales. | Lot 3 · A | 2 |
| 6 | Restitution et démonstration. Superset, Grafana, API de lecture et trois vues opérateur. Déroulé chronométré en six étapes, contexte d’exécution et résultats observés. | Lot 4 · C | 2 |
| 7 | Gouvernance, RGPD et limites. Données réelles, données synthétisées en démo et exigences d’un système réel. Conservation, balayage du dépôt, simulation par rejeu, délai non mesurable, absence de disponibilité des sièges et proposition soumise à l’opérateur. Complications 8 et 9. | Lot 4 · C | 2 |
| 8 | Conclusion, références et contribution. Récapitulatif des preuves et limites, références, fiche de contribution individuelle appuyée sur les PR et revues. | Lot 5 · A avec B et C | 2 |
| | **Total cible** | | **18** |

## Figures et tableaux prévus

| Repère | Support attendu | Source exacte et périmètre |
| --- | --- | --- |
| T1 · §2 | Réduction du périmètre BTS et qualité Silver. Lignes avant/après filtrage, rejets, couverture METAR, et durée Bronze avec ses bornes de mesure. | [Volumes BTS 2024 mesurés](conformite-cdc.md#volumes-bts-2024-mesurés), [couverture METAR](conformite-cdc.md#couverture-metar-mesurée) et [build Silver](conformite-cdc.md#phase-2--build-silver-33-et-complications-1-et-4). Périmètre dans [perimeter.yaml](../config/perimeter.yaml). |
| F1 · §3 | Schéma de flux Lambda. Identifier les entrées, Bronze/Silver/Gold, le module commun, le rejeu Kafka, Airflow, le registre MLflow et les sorties de restitution. | [CDC §3.2–3.4](../CAHIER_DES_CHARGES.pdf), [README](../README.md), [interface de features](interface-features.md) et [catalogue Gold](dictionnaire-gold.md). Figure de conception sans valeur mesurée. |
| T2 · §3 | Recette batch, preuves de qualité et résultats. Indiquer la machine et le run lorsqu’ils sont connus. | [PR #47](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/47) et [conformité CDC](conformite-cdc.md). Attribuer les durées à l’exécution documentée et distinguer le temps de recette batch du chrono de démo. |
| F2 · §4 | Frise des splits UTC et effectifs Gold. Janvier–septembre, octobre, novembre–décembre. | [Vérification de Gold avant l’entraînement](entrainement-ml.md#vérification-de-gold-avant-lentraînement) et [Gold, partie A](conformite-cdc.md#phase-3--adaptateur-batch-gold-partie-a) : train 68 527 089, validation 8 464 164, test 14 723 594, total 91 714 847 paires. |
| T3 · §4 | Preuve de parité sur le rejeu figé, versions, dimensions et écart. | [Configuration de parité](../config/parity.yaml) et [essais de phase 4](essais-phase4.md) : Silver v0, Gold v3, 5 546 lignes, 31 colonnes, zéro écart sur les features. |
| T4 · §5 | Résultats du modèle et baseline par split. | [Publication du run gelé dans #30](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/30#issuecomment-7505068398). Pour une matrice de confusion ou une autre métrique absente de cette publication, utiliser uniquement un résultat déjà publié et attribué au même run. Signaler les valeurs sans source publiée. |
| T5 · §5 | Répartition des niveaux de risque, comptes de validation et coût relatif. | [Run de scoring de validation #59](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/59) et [décisions Superset #42](superset.md#décisions-de-a-pour-les-cinq-critères-de-42). 668 860 élevées, 664 256 moyennes, 7 131 048 faibles sur 8 464 164 paires scorées. 435 963 FP et 201 098 FN, soit 1 642 551 unités relatives selon l’hypothèse retenue. |
| F3 · §5 | Barres d’importance globale du GBT par famille de variables. | [Export versionné du modèle v1](../config/model_importance_v1.json). Légender « importance globale du modèle ». |
| F4 · §6 | Captures Superset, Grafana et application opérateur. Indiquer la table, la fenêtre et les unités dans chaque légende. | [Captures du panneau prédictif](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/60#issuecomment-7717566637), [captures et relevé de répétition #63](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/63#issuecomment-7748974025) et [script de démo](demo-46.md). Récupérer auprès de B ou C les captures de la répétition si elles sont hors Git. |
| T6 · §6 | Chrono des six étapes et contrôles de la démo. | [Relevé de B](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/63#issuecomment-7748974025) et [clôture #46](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/46#issuecomment-7752165330) : 739 s avec comptages, 660 s sans, 98 départs, 5 546 scores, 1 041 alertes. Les 1 057 offsets Kafka comprennent 16 marqueurs de transaction. |
| T7 · §7 | Tableau de conservation et registre des limites. | [Règles de gouvernance](gouvernance.md), [conformité de phase 5](conformite-cdc.md#phase-5--gouvernance-et-restitution-45) et [preuve de balayage #62](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/62). Reporter le SHA et le périmètre du balayage depuis sa sortie. |

## Règles de provenance des chiffres

- Modèle de référence : `correspondance-manquee-gbt` v1, run gelé `2030ee9f0c6c4d3d947d617a0e256c92`, seuil d’alerte **0,143**. Le seuil maximise le rappel sous contrainte de précision d’au moins 30 % sur validation. La borne **0,07** est une convention d’affichage. [Configuration du seuil](../config/thresholds.yaml) · [Protocole ML](entrainement-ml.md#seuil-figé-avant-le-test)
- Précision **30,03 %**, rappel **48,20 %** et coût `FP × 1 + FN × 6` sur la **validation d’octobre 2024**. Le coût est une hypothèse post-hoc exprimée en unités relatives. Utiliser les dénominateurs des paires labellisées pour les métriques de classification et de toutes les paires scorées pour les parts par niveau. [Rapport #59](https://github.com/yassineHDG/bigdata-correspondance-manquee/pull/59) · [Validation v1](../config/model_validation_v1.json)
- Jeu de test novembre–décembre 2024 : citer uniquement les **métriques déjà publiées du run gelé**. Aucun nouveau calcul, entraînement, réglage de seuil ou re-scoring du test. [Consultations du test](entrainement-ml.md#consultations-du-test) · [Publication #30](https://github.com/yassineHDG/bigdata-correspondance-manquee/issues/30#issuecomment-7505068398)
- Superset prédictif : scores d’**octobre 2024**, `daily_hub_levels`. Le taux observé `daily_hub_risk` est un agrégat séparé sur la Gold. L’application opérateur présente l’**extrait du rejeu du 1er juillet 2024**. Mentionner la fenêtre nominale [12 h 00, 12 h 05[ UTC et distinguer l’étendue réellement observée des événements si elle est citée. Les chiffres du rejeu et ceux de la validation décrivent des populations différentes. [Superset](superset.md) · [Script de démo](demo-46.md)
- Pour chaque chiffre, noter la période UTC, le split ou la population, l’unité, le dénominateur, et le lien précis vers le tableau, la ligne, le commit ou le rapport d’exécution. Si une mesure manque, écrire « non mesuré ». Si des exécutions diffèrent, rattacher chaque résultat à son run.

## Gabarit et procédure de validation

- Rapport technique en français, **PDF A4**, source éditable versionnée dans le dossier de rapport retenu par le lot 5. Titres numérotés sur trois niveaux au maximum, sommaire automatique et pages numérotées. Proposition : corps de 11 points et marges de 2,5 cm.
- Figures et tableaux numérotés et appelés dans le texte. Légende sous la figure, titre au-dessus du tableau. Indiquer ce que le lecteur doit comparer, le périmètre, l’unité et la source. Utiliser des libellés lisibles et des styles qui restent distincts sans couleur. Nombres au format français.
- Références numérotées `[R1]`, `[R2]`, avec titre, section ou ancre, URL et, pour le dépôt, SHA si la version importe. Préférer le résultat d’exécution lié à un run ou à une PR aux valeurs recopiées dans plusieurs documents.
- Lot 5 : assembler le PDF, faire la relecture croisée A → B → C → A, vérifier les sources et les neuf complications du CDC. Préparer **10 à 15 diapositives**, la fiche de contribution individuelle, la répétition sur volume Superset neuf et la release `v1.0-soutenance` prévues par le CDC §11.2–12.3.
- Validation du plan : B et C relisent la répartition et les sources avant rédaction. Après leur accord, A fusionne la PR liée par `Refs #64` et clôture #64.
