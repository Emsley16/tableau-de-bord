/* Suivi FC PSE : service worker.
   Rôle : rendre le programme utilisable sans réseau (remise, sous-sol, zone blanche).
   Réseau d'abord, sans passer par le cache du navigateur : ce qui est publié arrive dès l'ouverture suivante.
   Le cache ne sert que de secours hors ligne. Ce fichier ne porte pas de numéro de version : il n'a pas à changer lors d'une mise à jour.
   Aucune donnée ne passe par ici : effectif, sessions et historique restent dans le navigateur de l'appareil. */

const CACHE = "suivi-fc-pse-v1";
const FICHIERS = ["./", "./index.html", "./manifest.webmanifest", "./version.json", "./icon-180.png", "./icon-192.png", "./icon-512.png", "./icon-512-maskable.png"];

self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FICHIERS)).catch(() => {}));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((noms) => Promise.all(noms.filter((n) => n.indexOf("suivi-fc-pse-") === 0 && n !== CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  if (new URL(e.request.url).origin !== location.origin) return;
  // Fichiers du programme : réseau d'abord (sans cache HTTP), cache en secours.
  e.respondWith(
    fetch(e.request, { cache: "no-store" })
      .then((rep) => {
        if (rep && rep.ok) { const copie = rep.clone(); caches.open(CACHE).then((c) => c.put(e.request, copie)).catch(() => {}); }
        return rep;
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then((r) => r || caches.match("./index.html")))
  );
});
