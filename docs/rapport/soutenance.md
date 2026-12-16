# J’ai raté ma correspondance

**Soutenance de Big Data décisionnel**

Yassine · Youssef · Mehdi

---

# Alerter assez tôt pour examiner une alternative

Le score est calculé à l’heure de départ prévue du vol entrant.

Une paire associe cet entrant à un vol sortant admissible. L’interface présente le risque estimé et laisse la proposition à l’opérateur.

Source : rapport, §1 et §2 · R1, R2

---

# Les vols et la météo alimentent le lakehouse

**US DOT/BTS et METAR IEM** sur le périmètre 2024 : AA, DL, UA et douze hubs.

- Bronze conserve les observations et leurs sources.
- Silver normalise les horaires, contrôle la qualité et reconstruit les paires.
- Gold contient **91 714 847 paires** de l’année 2024 UTC.

Source : rapport, §2 et §3 · R3, R5, R10

---

# Trois décisions structurent la qualité des données

- **Complication 1.** MCT domestique de 45 min, avec label séparé des variables du modèle.
- **Complication 4.** Horodatage UTC, heure locale conservée et tests autour du changement d’heure. Jointure METAR avant T.
- **Complication 6.** Périmètre filtré et volumes documentés pour rendre la chaîne exécutable.

Le taux Silver de labels positifs de **7,2557 %** couvre **toutes périodes 2024**, parmi les paires labellisées.

Source : rapport, T1 · R2, R3, R9

---

# Le batch et le streaming partagent le calcul des variables

- Le batch reconstruit Bronze, Silver et Gold. Airflow orchestre les contrôles, le cube et l’entraînement.
- Le flux rejoue les départs dans Kafka. Spark applique le modèle MLflow avant la publication des alertes.
- **Complication 5.** Sur le rejeu figé, le test compare 5 546 lignes et 31 colonnes, avec zéro différence rapportée.

Source : rapport, F1 et T3 · R4, R13, R19

---

# L’évaluation suit l’ordre du calendrier

| Période UTC de T | Usage | Paires Gold |
|---|---|---:|
| Janvier à septembre 2024 | Entraînement | 68 527 089 |
| Octobre 2024 | Validation et choix du seuil | 8 464 164 |
| Novembre et décembre 2024 | Évaluation publiée | 14 723 594 |

**Complication 2.** Liste blanche à T et split temporel. Le rapport réutilise les métriques du test déjà publiées.

Source : rapport, F2 · R15, R18, R20

---

# Le seuil 0,143 découle d’une contrainte de précision

**Complication 3.** Le GBT v1 pondère la classe positive et corrige les cotes du score. Sur la validation, le seuil maximise le rappel sous une précision minimale de 30 %.

Run gelé **2030ee9f**. La recette Airflow **42883f64** a son propre seuil, **0,144**.

Source : rapport, §4 et §5 · R18, R20, R23

---

# Le GBT atteint 48,20 % de rappel en validation

| Indicateur | Validation octobre | Test novembre–décembre |
|---|---:|---:|
| PR-AUC du GBT | 0,3528 | 0,4104 |
| PR-AUC toujours négatif | 0,0462 | 0,0578 |
| Précision du GBT | 30,03 % | 31,89 % |
| Rappel du GBT | 48,20 % | 55,41 % |

Métriques publiées du run gelé **2030ee9f**, seuil **0,143**.

Source : rapport, T4 · R20

---

# Les panneaux Superset distinguent observation et prédiction

**7,26 %** de correspondances ratées, **toutes périodes 2024** parmi les paires labellisées.

La part prédite par hub porte sur les scores de **validation d’octobre 2024**. Les niveaux sont élevé ≥ 0,143, moyen de 0,07 inclus à 0,143 exclu, faible < 0,07.

Le coût relatif **1 642 551** illustre une hypothèse post-hoc **FP × 1 + FN × 6**.

Source : rapport, F4a et T5 · R21, R22, R26

---

# Le rejeu a produit 5 546 scores et 1 041 alertes

**Complication 7.** Simulation par rejeu du **1er juillet 2024**, fenêtre nominale 12 h 00 à 12 h 05 UTC, **98 départs**. Watermark et reprise contrôlés.

Répétition chez B : **739 s avec comptages, 660 s sans**. Superset vérifié visuellement hors chrono. L’offset Grafana **1 057** comprend **16 marqueurs** et ses couleurs sont des valeurs par défaut.

Source : rapport, F4b et T6 · R29, R32

---

# L’opérateur examine la proposition

**Complication 8.** L’API sert l’extrait de juillet en lecture seule. Les vues présentent la liste, le détail et les aéroports.

Les alternatives ont une **disponibilité non vérifiée** et peuvent partir le lendemain. Les billets séparés sont signalés comme non protégés. Le bouton propose une action à l’opérateur.

Source : rapport, §6 et §7 · R30, R31

---

# Gouvernance et limites de la démonstration

**Complication 9.** Sources publiques, règles de conservation et accès de démonstration limités à la boucle locale. Le rapport distingue la démonstration et les exigences d’un système réel.

La disponibilité des sièges reste inconnue et le délai entre alerte et arrivée demeure non mesurable. Les chiffres de validation d’octobre et ceux de l’application sur le rejeu de juillet décrivent des populations distinctes.

Source : rapport, §7 · R28, R31, R33
