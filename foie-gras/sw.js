/* Foie gras mi-cuit — service worker.
   Rôle : rendre l'application utilisable sans réseau (en cuisine, au sous-sol, en gîte).
   Réseau d'abord, sans passer par le cache du navigateur : ce qui est publié arrive
   dès l'ouverture suivante. Le cache ne sert que de secours hors ligne.
   Ce fichier ne porte pas de numéro de version : il n'a pas à être modifié lors d'une mise à jour.
   Aucune donnée personnelle ne transite ici : les réglages restent sur l'appareil. */

const CACHE = "foie-gras-v1";
const FICHIERS = [
  "./", "./index.html", "./manifest.webmanifest", "./version.json",
  "./icon-180.png", "./icon-192.png", "./icon-512.png", "./icon-512-maskable.png"
];
const POLICES = ["https://fonts.googleapis.com", "https://fonts.gstatic.com"];

self.addEventListener("install", e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FICHIERS)).catch(() => {}));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(noms => Promise.all(noms.filter(n => n.indexOf("foie-gras-") === 0 && n !== CACHE).map(n => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const origine = new URL(e.request.url).origin;

  // Polices : cache d'abord, rafraîchi en arrière-plan.
  if (POLICES.indexOf(origine) >= 0) {
    e.respondWith(
      caches.open(CACHE).then(c => c.match(e.request).then(enCache => {
        const reseau = fetch(e.request).then(rep => { c.put(e.request, rep.clone()).catch(() => {}); return rep; });
        return enCache || reseau;
      }))
    );
    return;
  }
  if (origine !== location.origin) return;

  // Fichiers de l'application : réseau d'abord (sans cache HTTP), cache en secours.
  e.respondWith(
    fetch(e.request, { cache: "no-store" })
      .then(rep => {
        if (rep && rep.ok) {
          const copie = rep.clone();
          caches.open(CACHE).then(c => c.put(e.request, copie)).catch(() => {});
        }
        return rep;
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || caches.match("./index.html")))
  );
});
