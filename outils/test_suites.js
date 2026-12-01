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
      q(215855, "SIDE_STORY", 1, "NOT_YET_RELEASED", { title: "ONE PIECE FILM: GOD VALLEY", idMal: 59999 }),
      q(215856, "SIDE_STORY", 1, "NOT_YET_RELEASED", { title: "ONE PIECE FILM: BAAD" }),
    ], { idMal: 21, mal_ids: [21], mal_tail: 21 }),
    // Deux series de l'historique pour une meme oeuvre : la suite une seule fois.
    serie(300, "Oeuvre A", [q(302, "SEQUEL", 2, "NOT_YET_RELEASED")], { idMal: 7000 }),
    serie(301, "Oeuvre A Season 2", [q(302, "SEQUEL", 1, "NOT_YET_RELEASED")]),
    // Serie que Quentin retirera de sa liste.
    serie(400, "Jamais vue", [q(401, "SEQUEL", 1, "NOT_YET_RELEASED")]),
    // Kaiju : AniList ne connait aucune suite a venir, MyAnimeList si, deux crans
    // apres le bout de chaine AniList (8001).
    serie(500, "Kaiju", [], { idMal: 8000, mal_ids: [8000, 8001], mal_tail: 8001 }),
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

  console.log("\n=== MYANIMELIST JOIGNABLE (reponses Jikan simulees) ===");
  {
    // Format documente de Jikan v4 : /anime/{id}/relations et /anime/{id}.
    const fiche = (mal_id, title, status, from, season = null) => ({ data: {
      mal_id, url: `https://myanimelist.net/anime/${mal_id}`, title, title_english: null, type: "TV",
      images: { jpg: { image_url: `https://cdn.myanimelist.net/${mal_id}.jpg`, large_image_url: `https://cdn.myanimelist.net/${mal_id}l.jpg` } },
      status, aired: { from: null, prop: { from } }, season, year: from.year,
    } });
    const rel = (...groupes) => ({ data: groupes.map(([relation, ids]) =>
      ({ relation, entry: ids.map(mal_id => ({ mal_id, type: "anime", name: `#${mal_id}`, url: "" })) })) });
    const JIKAN_SIMULE = {
      "/anime/5004": fiche(5004, "Frieren S4", "Not yet aired", { day: null, month: 4, year: 2027 }),
      "/anime/59999": fiche(59999, "ONE PIECE FILM: GOD VALLEY", "Not yet aired", { day: 12, month: 12, year: 2026 }),
      // One Piece : le film deja connu d'AniList, et un special que seul MAL connait.
      "/anime/21/relations": rel(["Side Story", [59999, 21001]], ["Adaptation", [13]]),
      "/anime/21001": fiche(21001, "ONE PIECE Special", "Not yet aired", { day: null, month: null, year: 2027 }),
      // Oeuvre A : AniList propose deja sa prochaine suite, la suite MAL est ignoree.
      "/anime/7000/relations": rel(["Sequel", [7001]]),
      "/anime/7001": fiche(7001, "Oeuvre A MAL", "Not yet aired", { year: 2027, month: 1 }),
      // Kaiju : 8001 est le bout de chaine AniList, 8002 terminee inconnue d'AniList, 8003 annoncee.
      "/anime/8000/relations": rel(["Sequel", [8001]]),
      "/anime/8001/relations": rel(["Prequel", [8000]], ["Sequel", [8002]]),
      "/anime/8002": fiche(8002, "Kaiju Season 3", "Finished Airing", { year: 2025, month: 4 }),
      "/anime/8002/relations": rel(["Prequel", [8001]], ["Sequel", [8003]]),
      "/anime/8003": fiche(8003, "Kaiju Season 4", "Not yet aired", { year: 2027, month: null }, "spring"),
    };
    const appels = [];
    const fetchSimule = async url => {
      if (!url.startsWith("https://api.jikan.moe/v4")) throw new Error("hors Jikan : " + url);
      const path = url.replace("https://api.jikan.moe/v4", "");
      appels.push(path);
      const corps = JIKAN_SIMULE[path];
      return corps ? { ok: true, status: 200, json: async () => corps }
                   : { ok: false, status: 404, json: async () => ({}) };
    };
    const store = new Map();
    const { S } = monter({ fetch: fetchSimule, store });
    S.JIKAN.gap = 0;
    await S.enrichirMal();
    const html = S.renderSuites(null);
    const extras = S.MAL.extras.map(x => x.f.id);
    check("Jikan a repondu, etat ok", S.MAL.etat === "ok");
    check("la suite que seul MAL connait est proposee, deux crans apres AniList", extras.includes(8003));
    check("avec l'etiquette « vue sur MyAnimeList »",
      html.includes("Kaiju Season 4") && html.includes("vue sur MyAnimeList"));
    check("et la date MAL, faute de mois, la saison", html.includes("printemps 2027"));
    check("la suite MAL terminee n'est pas proposee", !extras.includes(8002));
    check("le film deja connu d'AniList n'est pas propose une deuxieme fois (idMal)",
      !extras.includes(59999) && (html.match(/GOD VALLEY/g) || []).length === 1);
    check("le special que seul MAL connait est propose", extras.includes(21001));
    check("AniList propose deja la suivante d'Oeuvre A : pas de suite MAL en plus", !extras.includes(7001));
    check("une relation deja connue d'AniList ne coute pas de fiche", !appels.includes("/anime/8001"));
    check("ecart de date : la date AniList reste, MAL annonce la sienne",
      html.includes("janvier 2027") && html.includes("MAL annonce avril 2027"));
    check("AniList sans date, MAL avec : l'ecart est signale", html.includes("MAL annonce décembre 2026"));
    check("2 suites MyAnimeList comptees dans la ligne du bas", S.renderMalNote().startsWith("2 suites trouvées"));
    const cache = JSON.parse(store.get("anime_veille_jikan") || "null");
    check("les reponses sont gardees dans le navigateur", !!cache && cache.v === 1 && "/anime/8003" in cache.items);

    // Rechargement le lendemain matin, reseau coupe : le cache de 24 h suffit.
    const { S: S2 } = monter({ store });
    S2.JIKAN.gap = 0;
    await S2.enrichirMal();
    check("dans les 24 h, le cache suffit sans reseau", S2.MAL.etat === "ok"
      && S2.MAL.extras.some(x => x.f.id === 8003));
    // Le surlendemain, le cache a expire : Jikan est redemande.
    const vieux = JSON.parse(store.get("anime_veille_jikan"));
    for (const k of Object.keys(vieux.items)) vieux.items[k].at -= 25 * 3600 * 1000;
    store.set("anime_veille_jikan", JSON.stringify(vieux));
    const { S: S3 } = monter({ store });
    S3.JIKAN.gap = 0; S3.JIKAN.timeout = 50;
    await S3.enrichirMal();
    check("au-dela de 24 h, le cache ne sert plus", S3.MAL.etat === "injoignable");
  }

  console.log("\n=== MYANIMELIST INJOIGNABLE ===");
  {
    // Comme depuis le PC : la connexion a Jikan ne repond jamais.
    let appels = 0;
    const pendu = (url, opts = {}) => new Promise((_, rej) => {
      if (String(url).includes("api.jikan.moe")) appels++;
      if (opts.signal) opts.signal.addEventListener("abort", () => rej(new Error("delai depasse")));
    });
    const store = new Map();
    const { S } = monter({ fetch: pendu, store });
    S.JIKAN.gap = 0; S.JIKAN.timeout = 50;
    const t0 = Date.now();
    await S.enrichirMal();
    const html = S.renderSuites(null);
    check("Jikan est declare injoignable", S.MAL.etat === "injoignable");
    check("apres deux essais seulement, sans insister", appels === 2 && Date.now() - t0 < 2000);
    check("la ligne discrete le dit", S.renderMalNote() === "MyAnimeList injoignable, suites AniList seulement");
    check("l'onglet garde les suites AniList, sans « Chargement »",
      html.includes("Suite 104") && !html.includes("Chargement") && !html.includes("vue sur MyAnimeList"));
    check("un echec n'est pas mis en cache", !store.has("anime_veille_jikan"));
  }

  console.log(`\n=== ${ok} verifications passees, ${ko} echecs ===`);
  process.exit(ko ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
