# Instructions pour les agents

Lire intégralement le [cahier des charges](CAHIER_DES_CHARGES.pdf) avant de coder. Travailler dans l’ordre des phases, avec une tâche par PR. Proposer le plan, attendre la validation, exécuter les vérifications pertinentes et partager les résultats réels pour la revue humaine.

- Attendre la validation de Silver et du label avant le ML. Respecter les cas limites et les tests du §5.
- Borner les features à l’information disponible à l’instant de décision et utiliser un découpage temporel. Rapporter PR-AUC, précision, rappel, matrice de confusion et baseline.
- Partager les schémas et les calculs de features entre batch et streaming et tester leur parité.
- Garder les données de travail, secrets et artefacts lourds hors de Git. Utiliser les variables d’environnement et `.env.example`.
- Suivre le §8 pour les branches, Conventional Commits, issues, PR et revues. Faire valider par l’humain la création de branche, l’ouverture de PR et la fusion.
- Appliquer les trois [skills frontend](docs/frontend-skills/) et la checklist du §10.6 pour les changements d’interface.

Toute évolution de ces règles doit être répercutée dans `CLAUDE.md` dans la même PR.