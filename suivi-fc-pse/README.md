# Suivi FC PSE

Tableau de bord de suivi de la formation continue aux premiers secours en équipe (PSE) d'un centre :
sessions, inscriptions, formateurs, état des lieux pour la hiérarchie.

Adresse : https://emsley16.github.io/tableau-de-bord/suivi-fc-pse/

## Aucune donnée ici

Ce dossier ne contient que le programme. **Il ne doit jamais contenir de donnée de personne** : ni effectif,
ni session, ni fichier de données, ni export de base, ni jeu d'essai des tests (il porte des noms).
Ce dépôt est public, et la page publiée l'est aussi.

Les données se chargent dans le programme depuis un fichier que l'utilisateur garde (« Réglages », « Données »,
« Charger un fichier de données »). Elles restent dans le navigateur de l'appareil et ne sont envoyées nulle part.

## Les fichiers

- `index.html` : le programme entier (règles, écrans, mise en page)
- `sw.js` : fonctionnement hors ligne
- `version.json` : édition publiée, lue à chaque ouverture
- `manifest.webmanifest` : déclaration d'installation
- `icon-180.png` : icône iPhone et iPad
- `icon-192.png`, `icon-512.png` : icônes Android et navigateur
- `icon-512-maskable.png` : icône recadrable Android

## Mettre à jour

Le programme se construit hors de ce dépôt (sources, données et tests sont gardés à part). La construction écrit
`index.html` et `version.json` avec la même édition. Publier consiste à remplacer ces fichiers ici.

À chaque ouverture et à chaque retour au premier plan, le programme installé compare son édition à `version.json`
et se recharge seul si elle diffère : aucune réinstallation n'est nécessaire, et les données de l'appareil ne sont
pas touchées. Si une saisie est en cours, il ne recharge pas : il propose la mise à jour par un bandeau.
Seule exception, l'icône sur iPhone, figée au moment de l'ajout à l'écran d'accueil.
