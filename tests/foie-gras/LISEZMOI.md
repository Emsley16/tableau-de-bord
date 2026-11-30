# Tests de Foie gras mi-cuit

À relancer avant toute modification de `foie-gras/index.html`.

    node tests/foie-gras/test_calc.js
    node tests/foie-gras/test_pwa.js

- `test_calc.js` : les calculs. Durées de cuisson et de bain glacé comparées à un second
  calcul indépendant (différences finies), doses, format du ballotin, calendrier,
  mode sans thermomètre (volumes d'eau, durée, fourchette de température à cœur).
- `test_pwa.js` : l'application. Manifeste, icônes, service worker limité au dossier,
  rechargement et recalcul hors ligne, carte d'installation, bouton de partage,
  mise à jour automatique (version identique dans `index.html` et `version.json`, rechargement unique).

Prérequis : Node.js, le paquet `playwright` (`npm install playwright`) et Google Chrome
(seul `test_pwa.js` en a besoin). La dernière ligne affiche `Tous les contrôles passent`
ou le nombre d'échecs.
