# Mettre à jour la page

La page interroge AniList à chaque ouverture, donc **les horaires de diffusion, le
retard et les suites se mettent à jour tout seuls**. Rien à faire pour ça.

Une seule chose ne se met pas à jour seule : **la liste des séries elle-même**.
Quand tu commences une nouvelle série sur Crunchyroll, elle n'apparaît pas tant
que l'historique n'a pas été récupéré à nouveau.

## La routine hebdomadaire

**Depuis le 2026-09-07, c'est automatique.** La tâche planifiée Windows
« Veille animes » lance `outils/routine_hebdo.py` **chaque dimanche à 19h**, avec
rattrapage si le poste était éteint. Elle enchaîne l'export Crunchyroll,
l'appariement AniList des seules séries neuves, la régénération, les tests, puis
le commit et le push. Tu n'as rien à faire.

- **La connexion à Crunchyroll se renouvelle seule** (voir plus bas). Le jour où
  Crunchyroll la refuse, la routine **t'envoie un code sur Telegram**, attend que
  tu le valides, puis continue.
- Elle refuse de publier une page cassée : `test_logique.js`,
  `test_rattachement.js`, `test_suites.js` et `test_suites.py` doivent passer,
  sinon rien n'est poussé.
- Trois garde-fous contre la publication d'un désastre silencieux : un historique
  vide, un historique qui a fondu de plus de 10 %, et un `anime.html`
  anormalement petit interrompent la routine.
- À la main : `.venv/Scripts/python.exe outils/routine_hebdo.py`,
  avec `--dry-run` pour tout faire sauf publier, et `--complet` pour réinterroger
  AniList sur toutes les séries au lieu des seules nouveautés.
- Journal dans `.routine.log`, non versionné.

Pour ajouter une série tout de suite sans attendre dimanche : onglet « Ma liste »,
la recherche en haut. Elle compte immédiatement dans les suggestions.

## La connexion à Crunchyroll

**Depuis le 2026-10-04, plus de cookie.** Le cookie `etp_rt` expirait sans
prévenir, et a laissé la page figée du 8 août au 4 octobre. `outils/crunchyroll.py`
se connecte désormais comme une application TV : un code saisi une fois sur
crunchyroll.com/activate rend un jeton que la routine renouvelle chaque semaine.
Aucun mot de passe n'est stocké.

- Le jeton vit dans `.crunchyroll-session.json`, à la racine, **jamais
  versionné** : il vaut un accès au compte.
- Crunchyroll ne dit pas combien de temps il vit. Quand il le refuse
  (`invalid_grant`), la routine envoie un code sur Telegram, jusqu'à trois codes
  de 5 minutes. Une panne réseau, elle, ne déclenche pas de code : la routine
  échoue et te prévient.
- Pour te reconnecter à la main, depuis le poste :

```bash
.venv/Scripts/python.exe outils/crunchyroll.py connexion
```

- Pour couper l'accès : sur crunchyroll.com, paramètres du compte, appareils
  connectés, retirer « Veille animes ».

L'ancien outil d'export (`.crunchyexporter/`) ne sert plus. Le module reprend sa
lecture de l'historique et le même format de `history.json`. Deux différences
mesurées : la pagination suit le curseur `next_page` (les numéros de page sont
refusés au-delà de 10), et chaque version audio d'un épisode a son propre
identifiant (`…JAJP`, `…FRFR`), donc une même série revue en VF compte deux fois
dans le total d'épisodes vus, comme avant.

## Relancer la récupération à la main

```bash
# Tout, de l'export au push
.venv/Scripts/python.exe outils/routine_hebdo.py

# Tout sauf le commit et le push
.venv/Scripts/python.exe outils/routine_hebdo.py --dry-run

# En réinterrogeant AniList sur toutes les séries, et pas seulement les nouvelles
.venv/Scripts/python.exe outils/routine_hebdo.py --complet
```

Norton inspecte le HTTPS sur ce poste : le venv embarque `pip-system-certs`,
sans quoi toutes les requêtes échouent en « certificate verify failed ».

## Regénérer seulement la page

Si seul le gabarit change, sans retaper AniList :

```bash
.venv/Scripts/python.exe outils/routine_hebdo.py --dry-run
```

La routine s'en charge et vérifie les tests au passage. Pour l'appel nu, il
faut un dossier de travail contenant `data/` et `page_template.html`, ce que
`routine_hebdo.py` monte pour toi dans `.travail/`.

## Le regroupement par œuvre

AniList compte un média par saison. « Jujutsu Kaisen » et « Jujutsu Kaisen 2nd
Season » y sont deux séries distinctes, avec deux notes possibles et deux lignes
dans le top. La page ramène tout ça à une seule œuvre : la racine de la chaîne
des prequels.

- Le rattachement demande une requête AniList par série. Il est fait **une seule
  fois**, en tâche de fond après le premier affichage, puis mis en cache dans le
  navigateur (`anime_veille_roots`). Les ouvertures suivantes ne le refont pas.
- Quand deux saisons portaient chacune une note, **la meilleure est conservée** :
  le top classe des œuvres, sur le souvenir global.
- Avant la toute première fusion, l'état complet est sauvegardé dans
  `anime_veille_backup_premerge`. C'est le filet si le résultat déplaît.
- La sauvegarde manuelle passe en `v3` et emporte le rattachement, pour que
  l'autre appareil n'ait pas à refaire les requêtes. Une sauvegarde `v2` reste
  lisible.
- Seuls les liens `PREQUEL` vers un format de série (TV, TV court, ONA) sont
  suivis. `PARENT` rattacherait les spin-offs et fusionnerait des œuvres
  distinctes.
- **Le cache porte un numéro de version** (`ROOTS_VERSION`). Il est mis en cache
  pour toujours, donc une erreur s'y installait définitivement : une requête
  perdue était enregistrée comme un verdict « pas de prequel », et la série
  restait séparée de son œuvre à jamais. Un échec n'est désormais plus écrit, et
  monter le numéro fait repartir le rattachement à zéro. **À monter à chaque
  changement de règle de rattachement.**
- `outils/test_rattachement.js` couvre ces deux points, réseau simulé. Il se
  lance comme `test_logique.js`, depuis un dossier contenant `anime.html`.

Conséquence voulue : une suite non vue d'une série que tu suis **n'apparaît plus
dans « Pour toi »**, puisque ce n'est pas une découverte. Elle remonte en tête de
l'onglet « Cette saison » avec la mention « Tu suis déjà ».

### La grille de calibrage, elle, est regroupée au build

L'écran « j'ai déjà vu » ne passait pas par ce rattachement : il affichait les
300 séries les plus populaires d'AniList telles quelles, donc **sept vignettes
pour Attack on Titan et six pour My Hero Academia**. Le rattachement du
navigateur ne pouvait rien y faire, il ne connaît que les séries de ta liste.

`fetch_popular` remonte donc les chaînes côté Python avant d'écrire la grille,
avec la même règle. Résultat mesuré : **300 saisons, 215 œuvres**.

- L'identifiant de la vignette reste la racine, pour rester d'accord avec le
  `rootOf` de la page. Mais **le titre et le visuel viennent du membre le plus
  populaire de la chaîne**, et c'est indispensable : AniList déclare
  « MONSTERS: 103 Mercies Dragon Damnation », un ONA de 1999, prequel de
  ONE PIECE. Nommer par la racine faisait disparaître One Piece de la grille.
- Le verrouillage d'une vignette se teste sur la racine, sinon
  « Attack on Titan » resterait décochable alors que la Final Season est dans
  ton historique.
- **Cas résiduel connu** : « That Time I Got Reincarnated as a Slime » garde
  deux vignettes. Sa saison 2 remonte à un OVA, format que la règle ne suit pas.
  Un cas sur 300, laissé tel quel plutôt que d'élargir la règle aux OVA.

## L'onglet « Suites à venir »

Refait le 2026-12-01. Mesure de départ : 13 suites affichées, 33 manquantes,
toutes connues d'AniList. Trois causes, trois corrections.

- **Toute la chaîne des `SEQUEL` est suivie.** Les séries sont appariées à leur
  saison 1, et seules les relations directes étaient lues : Frieren S2 terminée
  cachait Frieren S3. `build_profile.py` (`compute_sequels`) parcourt la chaîne
  en largeur, à l'abri des boucles, par requêtes groupées de 10 avec pause et
  reprise sur 429. Les `SIDE_STORY` et `ALTERNATIVE` restent au premier niveau
  (les films One Piece). La page ne propose que la **prochaine** suite à venir
  au-delà de ce qui est vu.
- **Les suites sont recalculées à chaque routine**, même en `--incremental` :
  l'appariement n'est pas refait, seule la chaîne est relue. Avant, le bloc était
  recopié tel quel et un statut « en cours » restait figé (Clevatess S2). Si
  AniList ne répond pas pour une série, ses anciennes suites sont gardées et la
  routine le signale. `--sans-suites` saute ce recalcul. La page relit en plus le
  statut des suites à l'ouverture.
- **Une suite n'est masquée que si elle est vue pour de vrai** : dans
  l'historique Crunchyroll, ou marquée à la main. Le test passait par
  `isInList`, qui répond oui pour tout ce qui est rattaché à une œuvre vue, donc
  pour toute suite dès sa diffusion (Black Clover S2, Tougen Anki). Les saisons
  marquées vues à la main sont gardées à l'identifiant près dans
  `anime_veille_vues_exactes`, car la fusion par œuvre remplace la saison par
  sa racine dans la liste. La sauvegarde manuelle les emporte.
- `last_season_seen` de Crunchyroll n'est utilisé que prudemment : son numéro de
  saison est souvent faux (Black Clover annonce 6 saisons pour 2 sur AniList).
- `outils/test_suites.py` (calcul de la chaîne, recalcul en `--incremental`) et
  `outils/test_suites.js` (choix de la suite, masquage) couvrent ces points.

### MyAnimeList en complément, par Jikan

AniList ne connaît pas toujours une suite déjà annoncée ailleurs. La page
interroge donc aussi MyAnimeList, par Jikan (`api.jikan.moe/v4`, API non
officielle, sans clé), **depuis le navigateur**, en tâche de fond après le rendu
AniList. L'onglet ne l'attend jamais.

- Pour chaque série vue : ses relations MAL (`/anime/{idMal}/relations`), puis
  la fiche (`/anime/{id}`) de chaque suite inconnue d'AniList. Une suite MAL
  terminée est suivie jusqu'à 3 crans pour trouver la prochaine à venir. Quand
  AniList propose déjà la prochaine suite, MAL n'apporte que side stories et
  versions alternatives.
- Dédoublonnage par `idMal` : tout ce qu'AniList connaît (chaîne complète,
  `mal_ids` du profil) est écarté avant même de demander la fiche.
- Une suite que seul MAL connaît porte l'étiquette « vue sur MyAnimeList ».
- Dates : celle d'AniList fait foi. Si MAL en annonce une autre (année, ou mois
  quand les deux en donnent un), la carte ajoute « MAL annonce … ».
- Débit : une requête toutes les 1,1 s, sous les limites de Jikan (3 par
  seconde, 60 par minute). Sur un 429, nouvel essai après une pause.
- Cache de 24 h dans le navigateur (`anime_veille_jikan`). La première
  ouverture du jour fait le gros du travail (quelques minutes, les cartes
  arrivent au fil de l'eau), les suivantes presque rien. Un échec n'est jamais
  mis en cache.
- **Si Jikan ne répond pas** (8 s par requête, deux échecs d'affilée), une
  ligne discrète en bas de l'onglet dit « MyAnimeList injoignable, suites
  AniList seulement », et l'onglet garde les suites AniList. C'est le cas depuis
  le poste de Nantes, où Jikan part en timeout ; il répond en 4G sur l'iPhone.
- `outils/test_suites.js` couvre les deux cas, Jikan simulé au format documenté.

## Le piège du 403 : « API temporarily disabled »

Si un script rend `The AniList API has been temporarily disabled due to severe
stability issues`, **ce n'est pas une panne**. AniList refuse les requêtes sans
`Origin` ni `Referer`, c'est-à-dire celles qui ne viennent pas d'un navigateur.
Le message est trompeur : au même moment, l'API répond normalement au site et à
la page de veille.

Les deux scripts envoient donc ces en-têtes (`HEADERS` dans `build_page.py` et
`build_profile.py`), et traitent le 403 par un message explicite. Le `Referer`
annonce la vraie page appelante, il n'usurpe pas anilist.co.

L'API a par ailleurs de vrais trous : environ une requête sur trois part en
timeout par moments. Les retries existants absorbent ça.


## Ce qui vit où

| Donnée | Emplacement | Publié ? |
|---|---|---|
| Liste des séries, suites, suggestions de départ | `index.html` | oui |
| Notes, ajouts manuels, séries écartées | stockage local du navigateur | non |
| Historique Crunchyroll brut | `donnees-locales/` | non |
| Jeton de connexion Crunchyroll | `.crunchyroll-session.json` | non |
| Jeton Telegram des alertes | `.telegram.env` | non |
| Journal de la routine | `.routine.log` | non |

Sauvegarde des notes : onglet « Ma liste », bouton
« Sauvegarder / restaurer mes notes ». C'est aussi le moyen de les transférer
d'un appareil à l'autre.
