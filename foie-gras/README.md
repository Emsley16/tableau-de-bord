# Foie gras mi-cuit

Recette du foie gras mi-cuit en ballotin, poché à basse température. On saisit le poids
du foie ; les doses, le format du ballotin, les durées de cuisson et de bain glacé et le
calendrier se recalculent.

Adresse : https://emsley16.github.io/tableau-de-bord/foie-gras/

## Les fichiers

Sept fichiers, tous dans ce dossier :

- `index.html` : l'application entière (recette, calculs, mise en page)
- `sw.js` : fonctionnement hors ligne
- `manifest.webmanifest` : déclaration d'installation
- `icon-180.png` : icône iPhone / iPad
- `icon-192.png`, `icon-512.png` : icônes Android et navigateur
- `icon-512-maskable.png` : icône recadrable Android

## Mettre à jour

Modifier `index.html`, puis changer le numéro de version à deux endroits : en bas de
`index.html` et dans `sw.js` (constante `VERSION`). Relancer les tests du dossier
`tests/foie-gras/` avant de publier.

## Limite

Les durées viennent d'un calcul de conduction de chaleur dans un cylindre. C'est une
estimation : la sonde à cœur reste l'arbitre.
