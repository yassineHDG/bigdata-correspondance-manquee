## Changement et raison

<!-- Décrire ce qui change et le besoin auquel la PR répond. Lier l’issue avec Closes #123 si la PR la termine. -->

## Vérification

<!-- Indiquer les commandes exécutées et joindre leur sortie réelle ou le lien du run. S’il n’y a pas de test automatisé applicable, indiquer la vérification effectuée. -->

## Documentation et CDC

<!-- Lister les documents mis à jour et préciser le numéro de la complication du §5 si elle s’applique. -->

- [ ] Aucun secret, jeu de données ni artefact lourd ajouté au dépôt.

## Interface

<!-- Supprimer cette section si la PR ne modifie pas l’interface. Joindre une capture et indiquer les écrans et navigateurs vérifiés. -->

- [ ] `$ui-design-laws` invoquée. Animations ≤ 300 ms, aucun easing linéaire, cibles ≥ 44 × 44 px, feedback < 400 ms et contraste ≥ 4,5:1.
- [ ] `$glisse-liquid-glass` invoquée. Version épinglée, réfraction vérifiée dans Chrome, verre dépoli vérifié dans Firefox et défilement fluide.
- [ ] `$anti-ai-slop` invoquée. Les 16 règles passent, l’audit ne relève aucun motif proscrit et les chiffres affichés proviennent de l’API Gold.
- [ ] Le risque est indiqué par un libellé et une icône en plus de la couleur.
- [ ] Le bandeau signale le rejeu et les passagers fictifs.
- [ ] Capture d’écran jointe.
