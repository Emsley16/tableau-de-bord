// Foie gras mi-cuit — vérification des calculs (durées, doses, format, calendrier).
// Lancement depuis la racine du dépôt : node tests/foie-gras/test_calc.js
const fs = require("fs");
const path = require("path");
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, "..", "..", "foie-gras", "index.html"), "utf8");
const src = html.split("/*CALC-START*/")[1].split("/*CALC-END*/")[0];
const api = new Function(src + "; return {besselJ1, thetaCenter, fourierFor, minutesToReach, cookMinutes, chillMinutes, coreTempAt, ballotinLength, autoShape, compute, fmtDuration, planDates, isoDay, simulateCore, mixTemp, mixVolumes, noThermoPlan, SERIES_COEF};")();

let fail = 0;
function check(name, got, want, tol) {
  const ok = Math.abs(got - want) <= tol;
  if (!ok) fail++;
  console.log((ok ? "OK  " : "FAIL") + " " + name + " : " + got + " (attendu " + want + " ± " + tol + ")");
}
function same(name, got, want) {
  const ok = got === want;
  if (!ok) fail++;
  console.log((ok ? "OK  " : "FAIL") + " " + name + " : " + got + " (attendu " + want + ")");
}

check("J1(2.404826)", api.besselJ1(2.404826), 0.519147, 1e-5);
check("J1(30.634606)", api.besselJ1(30.634606), -0.144166, 1e-5);
check("theta(0.5)", api.thetaCenter(0.5), 1.60197 * Math.exp(-5.7832 * 0.5), 1e-3);
check("theta(0.001) borné", api.thetaCenter(0.001), 1, 1e-9);
check("inverse", api.thetaCenter(api.fourierFor(0.0769)), 0.0769, 1e-6);

// Contrôle indépendant par différences finies (cylindre 1D radial, schéma explicite), chauffe et refroidissement
function fdMinutes(dCm, tSurround, tInit, tTarget, alpha) {
  const R = dCm / 200, N = 60, dr = R / N, dt = 0.2 * dr * dr / alpha;
  let T = new Array(N + 1).fill(tInit); T[N] = tSurround;
  let t = 0;
  const heating = tSurround > tInit;
  while (heating ? T[0] < tTarget : T[0] > tTarget) {
    const U = T.slice();
    U[0] = T[0] + 4 * alpha * dt / (dr * dr) * (T[1] - T[0]);
    for (let i = 1; i < N; i++) {
      const r = i * dr;
      U[i] = T[i] + alpha * dt * ((T[i + 1] - 2 * T[i] + T[i - 1]) / (dr * dr) + (T[i + 1] - T[i - 1]) / (2 * dr * r));
    }
    U[N] = tSurround; T = U; t += dt;
  }
  return t / 60;
}
for (const d of [5, 6, 7]) {
  check("cuisson, série vs différences finies Ø" + d, api.cookMinutes(d, 58, 54, 1.1e-7), fdMinutes(d, 58, 6, 54, 1.1e-7), 0.6);
  check("bain glacé, série vs différences finies Ø" + d, api.minutesToReach(d, 2, 58, 10, 1.0e-7), fdMinutes(d, 2, 58, 10, 1.0e-7), 0.6);
}

// Bain glacé : toujours sous la limite de 2 h, pour tous les diamètres et bains
console.log("\nBain glacé (min) par diamètre, bain 58 °C :", [5, 5.5, 6, 6.5, 7].map(d => d + " cm → " + api.chillMinutes(d, 58)).join(" ; "));
for (const d of [5, 5.5, 6, 6.5, 7]) for (const tb of [56, 57, 58, 59, 60]) {
  const c = api.chillMinutes(d, tb);
  if (!(c > 0 && c <= 120)) { fail++; console.log("FAIL bain glacé hors limite", d, tb, c); }
}

// Calendrier
let p = api.planDates("2026-12-24");
same("préparation", api.isoDay(p.prep), "2026-12-20");
same("achat", api.isoDay(p.buy), "2026-12-19");
same("cuisson", api.isoDay(p.cook), "2026-12-21");
same("limite", api.isoDay(p.limit), "2026-12-28");
p = api.planDates("2027-01-01");
same("cuisson (changement d'année)", api.isoDay(p.cook), "2026-12-29");
same("limite (changement d'année)", api.isoDay(p.limit), "2027-01-05");
p = api.planDates("2027-03-29"); // passage à l'heure d'été le 28 mars 2027
same("cuisson (heure d'été)", api.isoDay(p.cook), "2027-03-26");
same("date invalide", api.planDates("n'importe quoi"), null);

// Sans thermomètre : la simulation à bain variable retrouve la formule quand le bain est constant
for (const d of [5, 6, 7]) {
  const sim = api.simulateCore(d, 1.1e-7, () => 58, 70);
  check("simulation à bain constant vs formule Ø" + d + " à 40 min", sim[40], api.coreTempAt(40, d, 58, 1.1e-7), 0.3);
  check("simulation à bain constant vs formule Ø" + d + " à 70 min", sim[70], api.coreTempAt(70, d, 58, 1.1e-7), 0.3);
}
check("mélange 1 L bouillant + 1 L froid", api.mixTemp(1, 1, 99, 12), 55.5, 1e-9);
console.log("\nSans thermomètre | poids | Ø | eau bouillante + froide | mélange | bain | durée | cœur attendu [fourchette]");
for (const hold of ["four", "serviettes"]) for (const w of [200, 300, 400, 500, 600, 700, 800, 1000, 1500, 2000]) {
  const sh = api.autoShape(w);
  const r0 = api.compute({ weight: w, salt: 12, n: sh.n, d: sh.d, tBath: 58, tCore: 54 });
  const p = api.noThermoPlan(w, sh.d, r0.liters, hold);
  console.log([hold, w + " g", "Ø" + sh.d, p.hot + " + " + p.cold + " L", p.mix.toFixed(1), p.start.toFixed(1), p.duration + " min",
    p.coreNom.toFixed(1) + " [" + p.coreMin.toFixed(1) + " – " + p.coreMax.toFixed(1) + "]"].join(" | "));
  const okVol = p.hot + p.cold >= r0.liters && p.hot + p.cold <= r0.liters + 1 && (p.hot * 2) % 1 === 0 && (p.cold * 2) % 1 === 0;
  const okDur = p.duration % 5 === 0 && p.duration >= 30 && p.duration <= 120;
  const okOrder = p.coreMin < p.coreNom && p.coreNom < p.coreMax;
  const okCore = p.reached && p.coreNom >= 55 && p.coreNom <= 60 && p.coreMax <= 64 && p.coreMin >= (hold === "four" ? 52 : 50);
  if (!(okVol && okDur && okOrder && okCore)) { fail++; console.log("FAIL plan sans thermomètre", hold, w, JSON.stringify({ okVol, okDur, okOrder, okCore })); }
}

// Tableau de résultats (proposition automatique)
console.log("\npoids | n × Ø | long. | 1re mesure / probable / limite | bain glacé | eau, préchauffe | sel poivre sucre alcool | parts");
for (const w of [200, 300, 400, 500, 600, 700, 800, 1000, 1500, 2000]) {
  const sh = api.autoShape(w);
  const r = api.compute({ weight: w, salt: 12, n: sh.n, d: sh.d, tBath: 58, tCore: 54 });
  console.log([w + " g", sh.n + " × " + sh.d, r.length.toFixed(1) + " cm",
    api.fmtDuration(r.first) + " / " + api.fmtDuration(r.probable) + " / " + api.fmtDuration(r.late),
    api.fmtDuration(r.chill), r.liters + " L, " + r.preheat + " °C",
    r.salt.toFixed(1) + " " + r.pepper.toFixed(1) + " " + r.sugar.toFixed(1) + " " + Math.round(r.alcohol),
    r.partsMin + "-" + r.partsMax, r.warn ? "⚠ " + r.warn : ""].join(" | "));
}
for (const d of [5, 5.5, 6, 6.5, 7]) for (const tb of [56, 57, 58, 59, 60]) for (let tc = 52; tc <= tb - 2; tc++) {
  const r = api.compute({ weight: 500, salt: 12, n: 1, d, tBath: tb, tCore: tc });
  if (!(r.first < r.probable && r.probable < r.late && r.first > 0)) { fail++; console.log("FAIL ordre", d, tb, tc, r.first, r.probable, r.late); }
}
console.log(fail ? "\n" + fail + " ÉCHEC(S)" : "\nTous les contrôles passent");
process.exit(fail ? 1 : 0);
