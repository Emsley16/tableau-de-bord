# Foie gras mi-cuit

Recette du foie gras mi-cuit en ballotin, poché à basse température. On saisit le poids
du foie ; les doses, le format du ballotin, les durées de cuisson et de bain glacé et le
calendrier se recalculent.

Adresse : https://emsley16.github.io/tableau-de-bord/foie-gras/

## Les fichiers

Huit fichiers, tous dans ce dossier :

- `index.html` : l'application entière (recette, calculs, mise en page)
- `sw.js` : fonctionnement hors ligne
- `version.json` : numéro de la version publiée, lu à chaque ouverture
- `manifest.webmanifest` : déclaration d'installation
- `icon-180.png` : icône iPhone / iPad
- `icon-192.png`, `icon-512.png` : icônes Android et navigateur
- `icon-512-maskable.png` : icône recadrable Android

## Mettre à jour

Modifier `index.html`, puis changer le numéro de version à deux endroits, à l'identique :
la constante `APP_VERSION` dans `index.html` et le fichier `version.json`. Relancer les
tests du dossier `tests/foie-gras/` avant de publier.

À chaque ouverture, l'application installée compare sa version à `version.json` et se
recharge seule si elle diffère : aucune réinstallation n'est nécessaire. Seule exception,
l'icône sur iPhone, figée au moment de l'ajout à l'écran d'accueil.

## Sans thermomètre

À l'étape 4, le mode « Sans thermomètre » remplace la mesure par des volumes : une part
d'eau bouillante et une part d'eau froide du robinet donnent un bain proche de 60 °C. La
chaleur est tenue au four à 60 °C ou, hors du feu, sous des serviettes. La durée est fixe
et la page affiche la fourchette de température à cœur attendue.

## Limite

Les durées viennent d'un calcul de conduction de chaleur dans un cylindre. C'est une
estimation : la sonde à cœur reste l'arbitre.
