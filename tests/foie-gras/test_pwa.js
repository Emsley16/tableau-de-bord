// Foie gras mi-cuit — vérification de l'application : manifeste, icônes, service worker, hors ligne, partage.
// Sert le dépôt comme GitHub Pages (/tableau-de-bord/foie-gras/).
// Lancement depuis la racine du dépôt : node tests/foie-gras/test_pwa.js
const http = require("http"), fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const root = process.argv[2] || path.join(__dirname, "..", "..");   // racine du dépôt (contient foie-gras/)
const PREFIX = "/tableau-de-bord";
let versionForcee = null;                       // simule la publication d'une nouvelle version
const TYPES = { ".json": "application/json", ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".png": "image/png", ".webmanifest": "application/manifest+json" };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split("?")[0]);
  if (p.indexOf(PREFIX) !== 0) { res.writeHead(404); return res.end(); }
  p = p.slice(PREFIX.length);
  if (p.endsWith("/")) p += "index.html";
  if (versionForcee && p.endsWith("/version.json")) { res.writeHead(200, { "Content-Type": "application/json" }); return res.end(JSON.stringify({ version: versionForcee })); }
  const file = path.join(root, p);
  if (!file.startsWith(root) || !fs.existsSync(file)) { res.writeHead(404); return res.end("404"); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
});
let fail = 0;
function ok(name, cond, detail) { if (!cond) fail++; console.log((cond ? "OK  " : "FAIL") + " " + name + (detail ? " : " + detail : "")); }

server.listen(0, async () => {
  const base = "http://localhost:" + server.address().port + PREFIX + "/foie-gras/";
  const browser = await chromium.launch({ channel: "chrome", args: ["--no-sandbox"] });
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));
  await page.goto(base, { waitUntil: "load" });

  // Manifeste et icônes
  const man = await page.evaluate(async () => {
    const href = document.querySelector('link[rel="manifest"]').href;
    const m = await (await fetch(href)).json();
    const icons = await Promise.all(m.icons.map(async i => {
      const r = await fetch(new URL(i.src, href));
      const b = await r.blob();
      const bmp = await createImageBitmap(b);
      return { src: i.src, status: r.status, w: bmp.width, h: bmp.height, sizes: i.sizes };
    }));
    const apple = document.querySelector('link[rel="apple-touch-icon"]').href;
    const ar = await fetch(apple); const ab = await createImageBitmap(await ar.blob());
    return { name: m.name, start: new URL(m.start_url, href).pathname, scope: new URL(m.scope, href).pathname, display: m.display, icons, apple: { status: ar.status, w: ab.width } };
  });
  ok("manifeste : nom", man.name === "Foie gras mi-cuit", man.name);
  ok("manifeste : start_url et scope dans le dossier", man.start === PREFIX + "/foie-gras/" && man.scope === PREFIX + "/foie-gras/", man.start);
  ok("manifeste : affichage autonome", man.display === "standalone");
  for (const i of man.icons) ok("icône " + i.src, i.status === 200 && i.sizes === i.w + "x" + i.h, i.w + "x" + i.h);
  ok("icône iOS 180", man.apple.status === 200 && man.apple.w === 180);

  // Service worker actif et limité au dossier
  const sw = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready;
    return { scope: new URL(reg.scope).pathname, state: reg.active && reg.active.state };
  });
  ok("service worker actif", sw.state === "activated" || sw.state === "activating", sw.state);
  ok("service worker limité au dossier foie-gras", sw.scope === PREFIX + "/foie-gras/", sw.scope);
  await page.waitForTimeout(800);
  await page.reload({ waitUntil: "load" });      // 2e passage : la page est sous contrôle du service worker
  await page.waitForTimeout(500);

  // Hors ligne : serveur coupé, la page doit se recharger et calculer
  await ctx.setOffline(true);
  await page.reload({ waitUntil: "domcontentloaded" });
  const off = await page.evaluate(() => ({
    time: document.getElementById("sum-time").textContent,
    salt: document.getElementById("q-salt").textContent,
    cook: document.getElementById("p-cook").textContent,
    installVisible: !document.getElementById("install-card").hidden
  }));
  ok("hors ligne : la page se recharge et calcule", off.time === "1 h 10" && off.salt === "6,0 g", JSON.stringify(off));
  await page.fill("#weight", "750");
  const t750 = await page.evaluate(() => document.getElementById("q-salt").textContent);
  ok("hors ligne : recalcul à 750 g", t750 === "9,0 g", t750);
  ok("carte d'installation visible dans le navigateur", off.installVisible);
  await ctx.setOffline(false);

  // Mode application installée : la carte d'installation disparaît
  const ctx2 = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const p2 = await ctx2.newPage();
  await p2.addInitScript(() => { Object.defineProperty(navigator, "standalone", { value: true }); });
  await p2.goto(base, { waitUntil: "load" });
  ok("carte d'installation masquée une fois installée", await p2.evaluate(() => document.getElementById("install-card").hidden));

  // Bouton de partage sans feuille de partage : le lien s'affiche
  await page.evaluate(() => { navigator.share = undefined; Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true }); });
  await page.click("#share-btn");
  const msg = await page.evaluate(() => document.getElementById("share-msg").textContent);
  ok("partage : le lien affiché est celui du dossier", msg.indexOf(PREFIX + "/foie-gras/") > 0, msg);

  // Mode sans thermomètre : bascule, valeurs, mémorisation
  await page.fill("#weight", "500");
  await page.click("#auto-btn").catch(() => {});
  await page.click("#thermo-no");
  const lire = () => page.evaluate(() => {
    const t = id => document.getElementById(id).textContent;
    const visibles = Array.from(document.querySelectorAll("#cook-nothermo [id]")).filter(e => e.children.length === 0 && e.textContent.trim() === "–" && !e.hidden).map(e => e.id);
    return { avec: document.getElementById("cook-thermo").hidden, sans: document.getElementById("cook-nothermo").hidden,
      hot: t("n-hot"), cold: t("n-cold"), dur: t("n-dur"), core: t("n-core"), range: t("n-range"), sum: t("sum-time"), sub: t("sum-bath"),
      materiel: t("m-thermo"), courbe: document.getElementById("chart-nt").children.length, vides: visibles, chill: t("c-chill"),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth };
  });
  let nt = await lire();
  ok("sans thermomètre : le bon bloc est affiché", nt.avec === true && nt.sans === false);
  ok("sans thermomètre : volumes, durée, cœur renseignés", nt.hot === "5 L" && nt.cold === "3,5 L" && nt.dur === "1 h 20" && /≈ 5\d °C/.test(nt.core) && /^5\d à 6\d °C$/.test(nt.range), JSON.stringify(nt));
  ok("sans thermomètre : résumé et matériel adaptés", nt.sum === "1 h 20" && nt.sub === "sans thermomètre" && nt.materiel.indexOf("Pas de thermomètre") > 0);
  ok("sans thermomètre : courbe tracée, aucun champ vide, pas de débordement", nt.courbe > 5 && nt.vides.length === 0 && !nt.overflow, JSON.stringify(nt.vides));
  await page.click("#hold-serviettes");
  const sv = await lire();
  ok("hors du feu : volumes et durée recalculés", sv.hot === "5,5 L" && sv.cold === "3 L" && sv.dur === "1 h 15", JSON.stringify({ hot: sv.hot, cold: sv.cold, dur: sv.dur }));
  if (process.argv[4]) await page.locator("#h-cook").scrollIntoViewIfNeeded(), await page.screenshot({ path: process.argv[4], fullPage: true });
  await page.reload({ waitUntil: "load" });
  const mem = await lire();
  ok("sans thermomètre : choix mémorisés après rechargement", mem.sans === false && mem.dur === "1 h 15");
  await page.click("#thermo-yes");
  const back = await page.evaluate(() => ({ avec: document.getElementById("cook-thermo").hidden, sum: document.getElementById("sum-time").textContent, sub: document.getElementById("sum-bath").textContent }));
  ok("retour au mode avec thermomètre", back.avec === false && back.sum === "1 h 10" && back.sub === "bain à 58 °C", JSON.stringify(back));

  // Mise à jour automatique : version.json identique à la version de la page, puis publication simulée
  const ver = await page.evaluate(async () => ({ page: APP_VERSION, fichier: (await (await fetch("version.json", { cache: "no-store" })).json()).version, pied: document.getElementById("app-version").textContent }));
  ok("version.json identique à la version de la page", ver.page === ver.fichier && ver.pied === "Version " + ver.page, JSON.stringify(ver));
  let chargements = 0;
  page.on("load", () => chargements++);
  await page.evaluate(() => { lastUpdateCheck = 0; checkUpdate(); });
  await page.waitForTimeout(1200);
  ok("même version : pas de rechargement", chargements === 0, chargements + " rechargement(s)");
  versionForcee = "9999.99.99";
  await page.evaluate(() => { lastUpdateCheck = 0; checkUpdate(); });
  await page.waitForTimeout(2500);
  ok("nouvelle version publiée : un seul rechargement, sans boucle", chargements === 1, chargements + " rechargement(s)");
  const apres = await page.evaluate(() => document.getElementById("sum-time").textContent);
  ok("après rechargement : la page fonctionne", /h|min/.test(apres), apres);
  versionForcee = null;

  ok("aucune erreur JavaScript", errors.length === 0, JSON.stringify(errors));
  if (process.argv[3]) await page.screenshot({ path: process.argv[3], fullPage: false });
  await browser.close(); server.close();
  console.log(fail ? "\n" + fail + " ÉCHEC(S)" : "\nTous les contrôles passent");
  process.exit(fail ? 1 : 0);
});
