"""Verifie le calcul des suites (lot 1) : chaine complete des SEQUEL, boucles,
position de Quentin, recalcul a chaque routine meme en --incremental.
Reseau simule, aucun appel a AniList.

    .venv/Scripts/python.exe outils/test_suites.py
"""
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_profile as bp                                    # noqa: E402

ok = ko = 0


def check(label, cond):
    global ok, ko
    if cond:
        ok += 1
        print(f"  ok    {label}")
    else:
        ko += 1
        print(f"  ECHEC {label}")


def node(mid, status="FINISHED", fmt="TV", mal=None, year=None):
    return {"id": mid, "idMal": mal, "type": "ANIME", "status": status, "format": fmt,
            "season": None, "seasonYear": year, "title": {"english": f"Serie {mid}", "romaji": None},
            "startDate": {"year": year, "month": None, "day": None}, "siteUrl": f"https://anilist.co/anime/{mid}"}


def media(mid, rels=(), **kw):
    m = node(mid, **kw)
    m["relations"] = {"edges": [{"relationType": rt, "node": n} for rt, n in rels]}
    return m




# --- une chaine type : S1 -> S2 -> S3 (NYR) -> S4 (NYR), un film en side story
S1, S2, S3, S4, FILM, SIDE2 = 1, 2, 3, 4, 50, 60
n2, n3, n4 = node(S2, mal=1002), node(S3, "NOT_YET_RELEASED", mal=1003), node(S4, "NOT_YET_RELEASED", mal=1004)
chaine = {
    S1: media(S1, [("SEQUEL", n2), ("SIDE_STORY", node(FILM, "NOT_YET_RELEASED", "MOVIE", mal=1050))], mal=1001),
    S2: media(S2, [("PREQUEL", node(S1)), ("SEQUEL", n3), ("SIDE_STORY", node(SIDE2, "NOT_YET_RELEASED", "MOVIE"))], mal=1002),
    S3: media(S3, [("PREQUEL", n2), ("SEQUEL", n4)], status="NOT_YET_RELEASED", mal=1003),
    S4: media(S4, [("PREQUEL", n3)], status="NOT_YET_RELEASED", mal=1004),
}

print("\n=== CHAINE COMPLETE DES SEQUEL ===")
r = bp.compute_sequels(S1, chaine)
ids = [q["id"] for q in r["sequels"]]
check("la saison 3, au-dela des relations directes, est trouvee", S3 in ids)
check("la saison 4 aussi, avec sa profondeur", any(q["id"] == S4 and q["depth"] == 3 for q in r["sequels"]))
check("la saison 2, terminee, n'est pas une suite a venir", S2 not in ids)
check("la side story du premier niveau est gardee", FILM in ids)
check("une side story plus loin dans la chaine ne l'est pas", SIDE2 not in ids)
check("les identifiants MAL de toute la chaine sont connus", {1001, 1002, 1003, 1004, 1050} <= set(r["mal_ids"]))
check("le bout de chaine pour MyAnimeList est la saison 4", r["mal_tail"] == 1004)

print("\n=== BOUCLE DANS LES RELATIONS ===")
boucle = {
    10: media(10, [("SEQUEL", node(11))]),
    11: media(11, [("SEQUEL", node(12, "RELEASING"))]),
    12: media(12, [("SEQUEL", node(10))], status="RELEASING"),   # 12 se dit suivie par 10
}
r = bp.compute_sequels(10, boucle)
check("une boucle SEQUEL ne bloque pas le calcul", r is not None)
check("et ne fait pas reapparaitre la racine", [q["id"] for q in r["sequels"]] == [12])

print("\n=== CE QUE QUENTIN A DEJA VU ===")
r = bp.compute_sequels(S1, chaine, seen_ids={S1, S3})
check("une suite de son historique n'est pas proposee", S3 not in [q["id"] for q in r["sequels"]])
check("celle d'apres l'est", S4 in [q["id"] for q in r["sequels"]])
check("sa profondeur vue est retenue", r["seen_depth"] == 2)

print("\n=== NUMERO DE SAISON CRUNCHYROLL ===")
r = bp.compute_sequels(S1, chaine, last_season=3)
check("en saison 3, les saisons d'avant comptent comme vues", r["seen_depth"] == 1)
check("la saison 3 elle-meme reste proposee", S3 in [q["id"] for q in r["sequels"]])
r = bp.compute_sequels(S1, chaine, last_season=4)
check("en saison 4, la saison 3 est derriere lui", S3 not in [q["id"] for q in r["sequels"]])
check("et la saison 4 reste proposee", S4 in [q["id"] for q in r["sequels"]])
# Black Clover : 6 chez Crunchyroll, deux saisons chez AniList.
bc = {
    97940: media(97940, [("SEQUEL", node(195604, "RELEASING"))]),
    195604: media(195604, [("PREQUEL", node(97940))], status="RELEASING"),
}
r = bp.compute_sequels(97940, bc, seen_ids={97940}, last_season=6)
check("un numero de saison invraisemblable est ignore", r["seen_depth"] == 0)
check("la saison 2 en cours reste proposee",
      [(q["id"], q["status"]) for q in r["sequels"]] == [(195604, "RELEASING")])

print("\n=== MAILLON ILLISIBLE ===")
partiel = {k: v for k, v in chaine.items() if k != S3}
check("un maillon non lu rend None, pas une liste tronquee", bp.compute_sequels(S1, partiel) is None)
absent = dict(chaine)
absent[S4] = None   # AniList ne connait pas ce media : c'est un verdict, pas un echec
check("un media inconnu d'AniList n'est pas un echec", bp.compute_sequels(S1, absent) is not None)

print("\n=== RECALCUL GROUPE, RESEAU SIMULE ===")
appels = []


def faux_fetch(table, echec=()):
    def fetch(ids):
        appels.append(list(ids))
        if any(i in echec for i in ids):
            return None
        return {i: table.get(i) for i in ids}
    return fetch


monde = dict(chaine)
monde.update(bc)
# Clevatess : la saison 2 etait RELEASING au profil, elle est terminee depuis.
monde[178869] = media(178869, [("SEQUEL", node(198946, "FINISHED"))])
monde[198946] = media(198946, [("PREQUEL", node(178869))])
series = [
    {"cr_title": "Chaine", "anilist_id": S1, "last_season_seen": 1,
     "sequels": [{"id": S2, "status": "NOT_YET_RELEASED"}]},
    {"cr_title": "Black Clover", "anilist_id": 97940, "last_season_seen": 6, "sequels": []},
    {"cr_title": "Clevatess", "anilist_id": 178869, "last_season_seen": 2,
     "sequels": [{"id": 198946, "status": "RELEASING", "relation": "SEQUEL"}]},
]
appels.clear()
faites, gardees = bp.refresh_sequels(series, fetch=faux_fetch(monde), pause=0)
check("toutes les series sont recalculees", faites == 3 and not gardees)
check("les requetes sont groupees (10 medias au plus)", all(len(c) <= bp.BATCH for c in appels))
check("une requete par rang de chaine, pas une par media", len(appels) <= 4)
check("le statut perime de Clevatess saison 2 disparait", series[2]["sequels"] == [])
check("Black Clover saison 2 est en cours",
      [(q["id"], q["status"]) for q in series[1]["sequels"]] == [(195604, "RELEASING")])
check("la chaine profonde est recalculee", S3 in [q["id"] for q in series[0]["sequels"]])

serie_echec = [{"cr_title": "Chaine", "anilist_id": S1, "sequels": [{"id": 999, "status": "RELEASING"}]}]
faites, gardees = bp.refresh_sequels(serie_echec, fetch=faux_fetch(monde, echec={S3}), pause=0)
check("un echec reseau garde les suites d'avant", serie_echec[0]["sequels"] == [{"id": 999, "status": "RELEASING"}])
check("et le signale", gardees == ["Chaine"])

print("\n=== --incremental RECALCULE AUSSI LES SUITES ===")
with tempfile.TemporaryDirectory() as tmp:
    os.makedirs(os.path.join(tmp, "data"))
    eps = [{"series_title": "Chaine", "season_number": 1, "episode_number": 3,
            "watched_at": "2026-11-01T10:00:00Z"}]
    with io.open(os.path.join(tmp, "data", "history.json"), "w", encoding="utf-8") as fh:
        json.dump({"episodes": eps}, fh)
    ancien = {"series": [{"cr_title": "Chaine", "anilist_id": S1,
                          "sequels": [{"id": S2, "status": "NOT_YET_RELEASED", "relation": "SEQUEL"}]}]}
    with io.open(os.path.join(tmp, "data", "profile.json"), "w", encoding="utf-8") as fh:
        json.dump(ancien, fh)

    recherches = []
    sauve = (bp.query_anilist, bp.gql_batch, bp.PAUSE, sys.argv, os.getcwd())
    bp.query_anilist = lambda t, retries=3: recherches.append(t)
    bp.gql_batch = faux_fetch(monde)
    sys.argv = ["build_profile.py", "--incremental"]
    os.chdir(tmp)
    try:
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            bp.refresh_sequels.__defaults__ = (None, 0)
            bp.main()
        with io.open(os.path.join(tmp, "data", "profile.json"), encoding="utf-8") as fh:
            nouveau = json.load(fh)
    finally:
        bp.query_anilist, bp.gql_batch, bp.PAUSE, sys.argv, cwd = sauve
        bp.refresh_sequels.__defaults__ = (None, bp.PAUSE)
        os.chdir(cwd)
    s = nouveau["series"][0]
    check("aucun nouvel appariement n'est lance", recherches == [])
    check("le bloc de suites n'est plus recopie tel quel",
          [q["id"] for q in s["sequels"]] != [S2])
    check("il porte la chaine complete", {S3, S4, FILM} <= {q["id"] for q in s["sequels"]})
    check("les compteurs viennent toujours de l'historique", s["watched_episodes"] == 1)

print(f"\n=== {ok} verifications passees, {ko} echecs ===")
sys.exit(1 if ko else 0)
