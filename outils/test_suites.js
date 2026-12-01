/* Verifie l'onglet « Suites a venir » sur le vrai script de anime.html :
   choix de la prochaine suite dans la chaine, masquage seulement si vue,
   statuts du moment. Profil de test injecte, reseau simule.
   Se lance comme test_logique.js, depuis un dossier contenant anime.html. */
const fs = require("fs");
const vm = require("vm");

const html = fs.readFileSync("anime.html", "utf-8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
if (!/\nconst PROFILE = .*;\r?\n/.test(script)) throw new Error("PROFILE introuvable dans anime.html");

/* ---------- profil de test ---------- */
const q = (id, relation, depth, status, extra = {}) =>
  ({ id, relation, depth, status, title: `Suite ${id}`, url: `https://anilist.co/anime/${id}`, ...extra });
const serie = (anilist_id, titre, sequels, extra = {}) =>
  ({ anilist_id, title_english: titre, title_romaji: titre, cover: "", genres: ["Action"],
     max_episode_seen: 12, watched_episodes: 12, last_watched: "2026-11-01T00:00:00Z",
     sequels, seen_depth: 0, ...extra });

const PROFIL = {
  generated_at: "2026-12-01T00:00:00Z",
  series: [
    // Chaine : S2 et S3 terminees, S4 annoncee, S5 annoncee plus loin.
    serie(100, "Frieren", [
      q(104, "SEQUEL", 3, "NOT_YET_RELEASED", { idMal: 5004, start: { year: 2027, month: 1 } }),
      q(105, "SEQUEL", 4, "NOT_YET_RELEASED", { idMal: 5005 }),
    ], { idMal: 5000, mal_ids: [5000, 5002, 5003, 5004, 5005], mal_tail: 5005 }),
    // Black Clover : la saison 2 est en diffusion.
    serie(97940, "Black Clover", [q(195604, "SEQUEL", 1, "RELEASING", { idMal: 60000 })],
      { idMal: 34572, mal_ids: [34572, 60000], mal_tail: 60000 }),
    // Clevatess : le profil dit en cours, AniList dit termine.
    serie(178869, "Clevatess", [q(198946, "SEQUEL", 1, "RELEASING")]),
    // One Piece : deux films en side story, une version alternative.
    serie(21, "ONE PIECE", [
      q(215855, "SIDE_STORY", 1, "NOT_YET_RELEASED", { title: "ONE PIECE FILM: GOD VALLEY" }),
      q(215856, "SIDE_STORY", 1, "NOT_YET_RELEASED", { title: "ONE PIECE FILM: BAAD" }),
    ], { idMal: 21, mal_ids: [21], mal_tail: 21 }),
    // Deux series de l'historique pour une meme oeuvre : la suite une seule fois.
    serie(300, "Oeuvre A", [q(302, "SEQUEL", 2, "NOT_YET_RELEASED")]),
    serie(301, "Oeuvre A Season 2", [q(302, "SEQUEL", 1, "NOT_YET_RELEASED")]),
    // Serie que Quentin retirera de sa liste.
    serie(400, "Jamais vue", [q(401, "SEQUEL", 1, "NOT_YET_RELEASED")]),
  ],
};

/* ---------- DOM minimal ---------- */
const el = () => new Proxy({
  innerHTML: "", textContent: "", value: "", hidden: false, disabled: false,
  dataset: {}, style: {},
  classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
  addEventListener() {}, closest: () => null, remove() {}, select() {}, parentElement: null,
}, { get: (t, k) => (k in t ? t[k] : undefined), set: (t, k, v) => (t[k] = v, true) });

function monter({ fetch, store = new Map() } = {}) {
  const ctx = {
    console,
    document: { getElementById: el, querySelector: el, querySelectorAll: () => [], addEventListener() {} },
    window: { scrollTo() {} },
    navigator: { clipboard: { writeText: async () => {} } },
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, v),
      removeItem: k => store.delete(k),
    },
    fetch: fetch || (async () => { throw new Error("reseau coupe pendant le test"); }),
    setTimeout, clearTimeout, Date, Math, JSON, Number, String, Object, Array, Set, Map, Error, Promise,
    AbortController,
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  const code = script.replace(/\nconst PROFILE = .*;\r?\n/, () => `\nconst PROFILE = ${JSON.stringify(PROFIL)};\n`) + `
;globalThis.__S = {
  suiteRows, renderSuites, addToList, removeFromList, mergeState, reallySeen, dateSuite,
  setRoots(map){ ROOTS = map; refreshListRoots(); },
  get SEEN_EXACT(){ return SEEN_EXACT; }, get ADDED(){ return ADDED; },
  get JIKAN(){ return typeof JIKAN === "undefined" ? null : JIKAN; },
  get MAL(){ return typeof MAL === "undefined" ? null : MAL; },
  enrichirMal: typeof enrichirMal === "undefined" ? null : enrichirMal,
  renderMalNote: typeof renderMalNote === "undefined" ? null : renderMalNote,
};`;
  vm.runInContext(code, ctx);
  return { S: ctx.__S, store };
}

let ok = 0, ko = 0;
const check = (l, c) => c ? (ok++, console.log("  ok    " + l)) : (ko++, console.log("  ECHEC " + l));
const ids = rows => rows.map(r => r.q.id);

(async () => {
  console.log("\n=== LA PROCHAINE SUITE DE LA CHAINE ===");
  {
    const { S } = monter();
    const r = ids(S.suiteRows(null));
    check("la saison 4, la plus proche a venir, est proposee", r.includes(104));
    check("la saison 5, plus loin, ne l'est pas encore", !r.includes(105));
    check("les deux films One Piece en side story sont proposes", r.includes(215855) && r.includes(215856));
    check("une suite commune a deux series de l'historique ne sort qu'une fois",
      r.filter(x => x === 302).length === 1);
    check("la date AniList est lisible", S.dateSuite({ start: { year: 2027, month: 1 } }) === "janvier 2027");
    check("faute de mois, la saison", S.dateSuite({ season: "SPRING", seasonYear: 2027, year: 2027 }) === "printemps 2027");
  }

  console.log("\n=== UNE SUITE N'EST MASQUEE QUE SI ELLE EST VUE ===");
  {
    const { S } = monter();
    // Sur le telephone, le rattachement a deja range Black Clover S2 sous son oeuvre.
    S.setRoots({ 195604: { root: 97940, title: "Black Clover", cover: "" } });
    let rows = S.suiteRows(null);
    const bc = rows.find(r => r.q.id === 195604);
    check("Black Clover saison 2, rattachee a une oeuvre vue, reste affichee", !!bc);
    check("et s'affiche en cours", bc && bc.q.status === "RELEASING" && S.renderSuites(null).includes("En cours"));

    S.addToList({ id: 104, title: "Frieren S4", cover: "", genres: [] });
    rows = S.suiteRows(null);
    check("marquee vue a la main, la saison 4 disparait", !ids(rows).includes(104));
    check("et la saison 5 prend sa place", ids(rows).includes(105));

    S.setRoots({ 104: { root: 100, title: "Frieren", cover: "" }, 195604: { root: 97940, title: "Black Clover", cover: "" } });
    S.mergeState();
    check("la fusion par oeuvre retire la saison de ADDED", !S.ADDED.some(a => a.id === 104));
    check("mais elle reste vue pour l'onglet Suites", !ids(S.suiteRows(null)).includes(104));

    S.removeFromList(400);
    check("les suites d'une serie retiree de la liste disparaissent", !ids(S.suiteRows(null)).includes(401));
  }

  console.log("\n=== LE MARQUAGE SURVIT A UN RECHARGEMENT ===");
  {
    const store = new Map();
    const { S } = monter({ store });
    S.addToList({ id: 104, title: "Frieren S4", cover: "", genres: [] });
    const { S: S2 } = monter({ store });
    check("la saison vue est relue du stockage", S2.reallySeen(104));
  }

  console.log("\n=== STATUTS DU MOMENT ===");
  {
    const { S } = monter();
    const live = { 198946: { id: 198946, status: "FINISHED" }, 104: { id: 104, status: "RELEASING" } };
    const rows = S.suiteRows(live);
    check("Clevatess saison 2, terminee depuis, n'est plus en cours", !ids(rows).includes(198946));
    check("une suite qui vient de commencer passe en cours",
      rows.find(r => r.q.id === 104)?.q.status === "RELEASING");
    check("les suites en cours viennent en tete", rows[0].q.status === "RELEASING");
  }

  console.log(`\n=== ${ok} verifications passees, ${ko} echecs ===`);
  process.exit(ko ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
