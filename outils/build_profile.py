"""Fait correspondre les series de l'historique Crunchyroll avec AniList.

Sortie : data/profile.json, la matiere premiere de la page de veille.
"""
import json
import sys
import time
import collections
import requests

sys.stdout.reconfigure(encoding="utf-8")

API = "https://graphql.anilist.co"

# AniList repond 403 aux requetes sans Origin ni Referer, sous couvert d'une
# « API temporairement desactivee ». Le message trompe : c'est un filtre contre
# les scripts, et le navigateur passe sans rien faire. Voir build_page.py.
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"),
    "Origin": "https://malov-lab.github.io",
    "Referer": "https://malov-lab.github.io/veille-animes/",
    "Accept": "application/json",
}

QUERY = """
query ($s: String) {
  Media(search: $s, type: ANIME) {
    id
    title { romaji english native }
    status
    episodes
    season
    seasonYear
    genres
    averageScore
    siteUrl
    coverImage { large }
    nextAiringEpisode { episode airingAt timeUntilAiring }
    relations {
      edges {
        relationType
        node {
          id type status season seasonYear format
          title { romaji english }
          startDate { year month }
          siteUrl
        }
      }
    }
  }
}
"""


def load_history(path="data/history.json"):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["episodes"]


def summarize_history(episodes):
    """Une entree par serie : nb d'episodes vus, dernier vu, episode max."""
    by_series = collections.defaultdict(list)
    for ep in episodes:
        by_series[ep["series_title"]].append(ep)

    out = []
    for title, eps in by_series.items():
        eps.sort(key=lambda e: e["watched_at"])
        out.append({
            "cr_title": title,
            "watched_episodes": len(eps),
            "last_watched": eps[-1]["watched_at"],
            "max_episode_seen": max((e.get("episode_number") or 0) for e in eps),
            "last_season_seen": eps[-1].get("season_number"),
        })
    out.sort(key=lambda s: s["last_watched"], reverse=True)
    return out


def query_anilist(title, retries=3):
    for attempt in range(retries):
        try:
            resp = requests.post(
                API, json={"query": QUERY, "variables": {"s": title}},
                headers=HEADERS, timeout=25,
            )
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 60))
                print(f"    [limite atteinte, pause {wait}s]")
                time.sleep(wait + 1)
                continue
            if resp.status_code == 403:
                print("    [403 : requete refusee, verifier Origin et Referer]")
                return None
            resp.raise_for_status()
            return resp.json().get("data", {}).get("Media")
        except requests.RequestException as exc:
            if attempt == retries - 1:
                print(f"    [echec reseau] {exc}")
                return None
            time.sleep(3)
    return None


def extract_sequels(media):
    """Suites et adaptations a venir, seulement ce qui n'est pas deja sorti."""
    sequels = []
    for edge in media.get("relations", {}).get("edges", []):
        node = edge["node"]
        if node.get("type") != "ANIME":
            continue
        if edge["relationType"] not in ("SEQUEL", "SIDE_STORY", "ALTERNATIVE"):
            continue
        sequels.append({
            "relation": edge["relationType"],
            "id": node["id"],
            "title": node["title"].get("english") or node["title"].get("romaji"),
            "status": node.get("status"),
            "format": node.get("format"),
            "season": node.get("season"),
            "year": (node.get("startDate") or {}).get("year") or node.get("seasonYear"),
            "url": node.get("siteUrl"),
        })
    return sequels


# ================= suites : toute la chaine des SEQUEL =================
#
# Crunchyroll regroupe les saisons sous un seul titre, donc chaque serie vue est
# appariee a la saison 1 d'AniList. Lire les seules relations directes ratait
# tout ce qui vient apres la saison 2 (30 suites manquantes, mesure du 30/11).
# On suit donc la chaine des SEQUEL jusqu'au bout, et on recalcule a chaque
# routine : les statuts bougent chaque semaine, l'appariement, lui, ne bouge pas.

UPCOMING = ("NOT_YET_RELEASED", "RELEASING")
SERIES_FORMATS = {"TV", "TV_SHORT", "ONA"}   # aligne sur la page et build_page.py
CHAIN_MAX = 25        # garde-fou de profondeur ; les boucles, elles, sont coupees par `vus`
BATCH = 10            # medias par requete, par alias GraphQL
PAUSE = 2.1           # AniList : 30 requetes par minute en mode degrade

NODE = ("id idMal type status format season seasonYear title { romaji english } "
        "startDate { year month day } siteUrl")
FRAG = NODE + " relations { edges { relationType node { %s } } }" % NODE


def _batch_query(ids):
    return "query { %s }" % " ".join(
        f"m{k}: Media(id: {mid}) {{ {FRAG} }}" for k, mid in enumerate(ids))


def gql_batch(ids, retries=4):
    """Plusieurs medias en une requete. Renvoie {id: media ou None}, ou None si
    la requete a echoue : un echec ne doit jamais passer pour « pas de suite »."""
    query = _batch_query(ids)
    for attempt in range(retries):
        try:
            r = requests.post(API, json={"query": query, "variables": {}},
                              headers=HEADERS, timeout=40)
            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", 60))
                print(f"    [limite atteinte, pause {wait}s]")
                time.sleep(wait + 1)
                continue
            if r.status_code == 403:
                print("    [403 : requete refusee, verifier Origin et Referer]")
                return None
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            data = r.json().get("data") or {}
            return {mid: data.get(f"m{k}") for k, mid in enumerate(ids)}
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries - 1:
                print(f"    [echec reseau] {exc}")
                return None
            time.sleep(3 * (attempt + 1))
    return None


def fetch_media(ids, media, fetch=None, pause=PAUSE):
    """Complete `media` ({id: media|None}) par paquets. Un id absent du dict
    apres coup signifie « pas pu le lire », None signifie « AniList ne le
    connait pas »."""
    fetch = fetch or gql_batch
    todo = [i for i in dict.fromkeys(ids) if i not in media]
    for k in range(0, len(todo), BATCH):
        chunk = todo[k:k + BATCH]
        got = fetch(chunk)
        if got is not None:
            media.update(got)
        if pause and k + BATCH < len(todo):
            time.sleep(pause)


def _edges(m):
    return [e for e in ((m or {}).get("relations") or {}).get("edges", [])
            if (e.get("node") or {}).get("type") == "ANIME"]


def _item(node, relation, depth):
    start = node.get("startDate") or {}
    titre = node.get("title") or {}
    return {
        "relation": relation,
        "id": node["id"],
        "idMal": node.get("idMal"),
        "title": titre.get("english") or titre.get("romaji"),
        "status": node.get("status"),
        "format": node.get("format"),
        "season": node.get("season"),
        "seasonYear": node.get("seasonYear"),
        "year": start.get("year") or node.get("seasonYear"),
        "start": {"year": start.get("year"), "month": start.get("month"), "day": start.get("day")},
        "url": node.get("siteUrl"),
        "depth": depth,
    }


def compute_sequels(root, media, seen_ids=(), last_season=None):
    """Suites a venir d'une serie vue, d'apres `media` deja charge.

    - SIDE_STORY et ALTERNATIVE : premier niveau seulement, comme avant.
    - SEQUEL : toute la chaine, couche par couche, protegee contre les boucles.
      Seules les suites NOT_YET_RELEASED ou RELEASING au-dela de ce que Quentin a
      vu sont gardees ; la page en propose la plus proche.

    Ce que Quentin a vu se lit de deux facons. Un maillon qui est lui-meme une
    serie de son historique (`seen_ids`). Et `last_season`, le numero de saison
    Crunchyroll du dernier episode vu : on le confronte aux saisons de format
    serie de la chaine, et seulement s'il tient dedans, car Crunchyroll numerote
    a sa facon (68 pour L'Attaque des Titans, 6 pour Black Clover qui n'a que
    deux saisons AniList). La saison en cours n'est jamais comptee comme vue :
    seules celles d'avant le sont.

    Renvoie None si un maillon n'a pas pu etre lu : l'appelant garde alors les
    suites d'avant plutot que d'en publier une liste tronquee.
    """
    if root not in media:
        return None
    seen_ids = set(seen_ids)
    m = media[root]
    out, mal_ids = [], set()
    if m and m.get("idMal"):
        mal_ids.add(m["idMal"])

    for e in _edges(m):
        n = e["node"]
        if e["relationType"] in ("SIDE_STORY", "ALTERNATIVE"):
            if n.get("idMal"):
                mal_ids.add(n["idMal"])
            if n.get("status") in UPCOMING and n["id"] not in seen_ids:
                out.append(_item(n, e["relationType"], 1))

    # Parcours en largeur des SEQUEL.
    chain, vus, frontier, depth = [], {root}, [root], 0
    while frontier and depth < CHAIN_MAX:
        depth += 1
        nxt = []
        for nid in frontier:
            if nid not in media:
                return None
            for e in _edges(media[nid]):
                if e["relationType"] != "SEQUEL":
                    continue
                n = e["node"]
                if n["id"] in vus:
                    continue
                vus.add(n["id"])
                chain.append((depth, n))
                nxt.append(n["id"])
        frontier = nxt
    # Le dernier rang doit lui aussi etre lu, pour savoir qu'il n'a pas de suite.
    if any(nid not in media for nid in frontier):
        return None

    seen_depth = max((d for d, n in chain if n["id"] in seen_ids), default=0)

    # Position d'apres le numero de saison Crunchyroll, si elle est plausible.
    # ordinal[i] = profondeur de la saison i+1 ; la racine doit etre une serie.
    if (m or {}).get("format") in SERIES_FORMATS:
        ordinal = [0] + [d for d, n in chain if n.get("format") in SERIES_FORMATS]
        if last_season and 1 < last_season <= len(ordinal):
            seen_depth = max(seen_depth, ordinal[last_season - 2])

    for d, n in chain:
        if n.get("idMal"):
            mal_ids.add(n["idMal"])
        if d > seen_depth and n["id"] not in seen_ids and n.get("status") in UPCOMING:
            out.append(_item(n, "SEQUEL", d))

    # Le bout de chaine connu d'AniList : MyAnimeList y cherchera une suite
    # qu'AniList n'aurait pas encore (page, lot 2).
    tail = (m or {}).get("idMal")
    if chain:
        last = max(d for d, _ in chain)
        bout = [n for d, n in chain if d == last]
        bout.sort(key=lambda n: n.get("format") not in SERIES_FORMATS)
        tail = bout[0].get("idMal") or tail

    return {
        "sequels": out,
        "seen_depth": seen_depth,
        "idMal": (m or {}).get("idMal"),
        "mal_ids": sorted(mal_ids),
        "mal_tail": tail,
    }


def refresh_sequels(series, fetch=None, pause=PAUSE):
    """Recalcule les suites de toutes les series, sans refaire l'appariement.

    Charge les series vues puis la chaine, rang par rang, en requetes groupees :
    une trentaine d'appels pour une centaine de series. Une serie dont un maillon
    n'a pas pu etre lu garde ses suites precedentes. Renvoie (recalculees, gardees).
    """
    media = {}
    seen_ids = {s["anilist_id"] for s in series if s.get("anilist_id")}
    layer = sorted(seen_ids)
    for _ in range(CHAIN_MAX + 1):
        fetch_media(layer, media, fetch, pause)
        nxt = set()
        for mid in layer:
            for e in _edges(media.get(mid)):
                if e["relationType"] == "SEQUEL" and e["node"]["id"] not in media:
                    nxt.add(e["node"]["id"])
        layer = sorted(nxt)
        if not layer:
            break

    recalculees, gardees = 0, []
    for s in series:
        if not s.get("anilist_id"):
            continue
        res = compute_sequels(s["anilist_id"], media, seen_ids, s.get("last_season_seen"))
        if res is None:
            gardees.append(s.get("cr_title"))
            continue
        s.update(res)
        recalculees += 1
    return recalculees, gardees


def charger_profil_existant(path="data/profile.json"):
    """Les appariements deja faits, indexes par titre Crunchyroll."""
    try:
        with open(path, encoding="utf-8") as fh:
            return {s["cr_title"]: s for s in json.load(fh).get("series", [])}
    except (OSError, ValueError, KeyError):
        return {}


def main():
    # --incremental : n'interroge AniList que pour les series jamais appariees.
    # Une serie deja trouvee ne change pas d'identite ; ses compteurs de
    # visionnage, eux, sont relus de l'historique a chaque passage. Ce qui est
    # volatil (prochain episode, statut) est de toute facon redemande en direct
    # par la page. Passe de ~100 requetes a quelques-unes.
    incremental = "--incremental" in sys.argv
    connus = charger_profil_existant() if incremental else {}

    series = summarize_history(load_history())
    if incremental:
        neuves = [s for s in series if s["cr_title"] not in connus]
        print(f"{len(series)} series, dont {len(neuves)} a interroger "
              f"({len(series) - len(neuves)} deja appariees).\n")
    else:
        print(f"{len(series)} series a faire correspondre.\n")

    matched, unmatched = [], []
    for i, entry in enumerate(series, 1):
        deja = connus.get(entry["cr_title"])
        if deja and deja.get("anilist_id"):
            # Les compteurs viennent de l'historique frais, le reste du cache.
            fusion = {**deja, **entry}
            matched.append(fusion)
            continue
        media = query_anilist(entry["cr_title"])
        if not media:
            unmatched.append(entry["cr_title"])
            print(f"{i:>3}/{len(series)}  NON TROUVE  {entry['cr_title']}")
        else:
            entry.update({
                "anilist_id": media["id"],
                "title_romaji": media["title"].get("romaji"),
                "title_english": media["title"].get("english"),
                "status": media.get("status"),
                "episodes_total": media.get("episodes"),
                "genres": media.get("genres", []),
                "score": media.get("averageScore"),
                "cover": (media.get("coverImage") or {}).get("large"),
                "url": media.get("siteUrl"),
                "next_airing": media.get("nextAiringEpisode"),
                "sequels": extract_sequels(media),
            })
            matched.append(entry)
            flag = "  <-- SUITE A VENIR" if any(
                s["status"] == "NOT_YET_RELEASED" for s in entry["sequels"]
            ) else ""
            print(f"{i:>3}/{len(series)}  ok  {entry['title_romaji'][:45]}{flag}")
        time.sleep(2.1)  # limite AniList : 30 requetes par minute

    # Les suites de TOUTES les series, y compris en --incremental : recopier le
    # bloc de l'appariement les figeait (statuts faux, suites jamais vues).
    if "--sans-suites" not in sys.argv:
        print("\nRecalcul des suites (chaine complete des SEQUEL)...")
        faites, gardees = refresh_sequels(matched)
        print(f"Suites recalculees : {faites}/{len(matched)}")
        if gardees:
            print(f"ATTENTION : {len(gardees)} series gardent leurs suites precedentes "
                  f"(maillon illisible) : {', '.join(gardees[:8])}")

    profile = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "matched_count": len(matched),
        "unmatched": unmatched,
        "series": matched,
    }
    with open("data/profile.json", "w", encoding="utf-8") as fh:
        json.dump(profile, fh, ensure_ascii=False, indent=2)

    print(f"\n=== RESULTAT ===")
    print(f"Correspondances : {len(matched)}/{len(series)}")
    print(f"Non trouvees    : {len(unmatched)}")
    for title in unmatched:
        print(f"  - {title}")

    # Filet : en incremental, un profil qui maigrit signale un incident (fichier
    # d'historique tronque, export partiel). Mieux vaut le dire que l'ecrire.
    if incremental and connus and len(matched) < len(connus):
        print(f"\nATTENTION : {len(connus)} series appariees avant, "
              f"{len(matched)} apres. L'historique a-t-il ete tronque ?")


if __name__ == "__main__":
    main()
