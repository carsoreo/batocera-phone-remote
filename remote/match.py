"""From what somebody said or typed to a title: words, not sentences, and no AI. Knows neither the box nor the
network."""
import difflib
import math
import re
import unicodedata

SPOKEN = {
    w: n
    for said in (
        "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf",
        "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce",
        "zéro un deux trois quatre cinq six sept huit neuf dix onze douze",
    )
    for n, w in enumerate(said.split())
}  # of a season or an episode, in the other languages of words/
NUMBERS = {
    w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())
}
ROMAN = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
    "xi": "11",
    "xii": "12",
    "xiii": "13",
    "xiv": "14",
    "xv": "15",
}
SAME = {
    "brothers": "bros",
    "versus": "vs",
    "doctor": "dr",
    "mister": "mr",
    "saint": "st",
    "nite": "night",
    "se7en": "7",
}
SHORT = {
    "gta": "grand theft auto",
    "cod": "call of duty",
    "ff": "final fantasy",
    "mgs": "metal gear solid",
    "dbz": "dragon ball z",
    "thps": "tony hawk pro skater",
    "lotr": "lord of the rings",
    "ssb": "super smash bros",
    "ssbm": "super smash bros melee",
    "dkc": "donkey kong country",
    "sotn": "symphony of the night",
    "oot": "ocarina of time",
    "botw": "breath of the wild",
    "kotor": "knights of the old republic",
}
# titles that TMDb finds only as they are written
ALSO = {"seven": "se7en", "alien 3": "alien3", "face off": "face/off", "walle": "wall-e", "wally": "wall-e"}
WEAK, BEHIND = 45, 40            # scores: below this it is no answer; this far behind the best it only gets in the way
EXACT = 0.12                     # more for a title that is word for word what was said
SMALL = {"the", "a", "an", "of", "and"}

# what the box calls its systems, and what people call them
SYSTEMS = {
    "3ds": ("Nintendo 3DS", "3ds"),
    "amiga500": ("Amiga", "amiga"),
    "atari2600": ("Atari 2600", "atari"),
    "atari5200": ("Atari 5200",),
    "atari7800": ("Atari 7800",),
    "c64": ("Commodore 64", "c64"),
    "dreamcast": ("Dreamcast",),
    "flatpak": ("App",),
    "gamecube": ("GameCube", "game cube"),
    "gamegear": ("Game Gear",),
    "gb": ("Game Boy", "gameboy"),
    "gba": ("Game Boy Advance", "gba", "gameboy advance", "advance"),
    "gbc": ("Game Boy Color", "gameboy color", "gbc"),
    "jaguar": ("Jaguar",),
    "lynx": ("Lynx",),
    "mastersystem": ("Master System",),
    "megacd": ("Mega CD", "sega cd"),
    "megadrive": ("Mega Drive", "genesis", "sega genesis", "megadrive"),
    "moonlight": ("Moonlight",),
    "n64": ("Nintendo 64", "n64"),
    "nds": ("Nintendo DS", "ds"),
    "nes": ("NES", "nintendo"),
    "pcengine": ("PC Engine", "turbografx"),
    "ports": ("Port",),
    "prboom": ("Doom",),
    "ps2": ("PlayStation 2", "ps2", "ps two"),
    "psp": ("PSP",),
    "psx": ("PlayStation", "ps1", "ps one", "playstation 1"),
    "sega32x": ("Sega 32X", "32x"),
    "snes": ("Super Nintendo", "snes", "super nes"),
    "steam": ("Steam",),
    "wii": ("Wii",),
    "3do": ("3DO",),
    "amiga1200": ("Amiga 1200",),
    "amigacd32": ("Amiga CD32", "cd32"),
    "amstradcpc": ("Amstrad CPC", "amstrad", "cpc"),
    "apple2": ("Apple II", "apple 2"),
    "atari800": ("Atari 800",),
    "atarist": ("Atari ST",),
    "atomiswave": ("Atomiswave",),
    "cdi": ("CD-i",),
    "chihiro": ("Sega Chihiro",),
    "colecovision": ("ColecoVision",),
    "daphne": ("Daphne",),
    "dos": ("DOS", "ms dos"),
    "fbneo": ("Arcade", "fbneo", "final burn neo"),
    "fds": ("Famicom Disk System",),
    "gameandwatch": ("Game & Watch",),
    "intellivision": ("Intellivision",),
    "jaguarcd": ("Jaguar CD",),
    "lindbergh": ("Sega Lindbergh",),
    "mame": ("MAME",),
    "model2": ("Sega Model 2", "model 2"),
    "model3": ("Sega Model 3", "model 3"),
    "msx1": ("MSX",),
    "msx2": ("MSX2",),
    "mugen": ("MUGEN",),
    "n64dd": ("Nintendo 64DD", "64dd"),
    "naomi": ("Sega Naomi", "naomi"),
    "naomi2": ("Sega Naomi 2", "naomi 2"),
    "neogeo": ("Neo Geo", "neogeo"),
    "neogeocd": ("Neo Geo CD",),
    "ngp": ("Neo Geo Pocket",),
    "ngpc": ("Neo Geo Pocket Color",),
    "odyssey2": ("Odyssey 2",),
    "openbor": ("OpenBOR",),
    "pc88": ("PC-88",),
    "pc98": ("PC-98",),
    "pcenginecd": ("PC Engine CD", "turbografx cd"),
    "pcfx": ("PC-FX",),
    "pico8": ("PICO-8",),
    "pokemini": ("Pokémon Mini",),
    "ps3": ("PlayStation 3", "ps3", "ps three"),
    "ps4": ("PlayStation 4", "ps4", "ps four"),
    "psvita": ("PS Vita", "vita", "playstation vita"),
    "satellaview": ("Satellaview",),
    "saturn": ("Saturn", "sega saturn"),
    "scummvm": ("ScummVM",),
    "sg1000": ("SG-1000",),
    "sgb": ("Super Game Boy",),
    "supergrafx": ("SuperGrafx",),
    "triforce": ("Triforce",),
    "vectrex": ("Vectrex",),
    "virtualboy": ("Virtual Boy",),
    "vpinball": ("Visual Pinball",),
    "wiiu": ("Wii U",),
    "windows": ("Windows",),
    "wswan": ("WonderSwan",),
    "wswanc": ("WonderSwan Color",),
    "x68000": ("Sharp X68000", "x68000"),
    "xbox": ("Xbox",),
    "xbox360": ("Xbox 360",),
    "zxspectrum": ("ZX Spectrum", "spectrum"),
}  # a system that is not here is shown by its short name

KINDS = {
    "movie": "movie",
    "film": "movie",
    "show": "show",
    "tv show": "show",
    "series": "show",
    "game": "game",
    "app": "game",
}
VERBS = (
    r"(?:play|open|start|launch|run|watch|put on|throw on|turn on|put|load|get|show me|show|find|see|let'?s (?:play"
    r"|watch)|set up|boot up|boot|fire up|pull up|bring up"
    # and the same in the languages of words/
    r"|spiele?|starte|[öo]ffne|zeige?|pon|abre|inicia|juega(?: a)?|lance|ouvre|mets|joue(?: [àa])?)"
)
LEAD = re.compile(
    r"^(?:(?:hey|hi|ok|okay|so|yo|um|uh|please|(?:can|could|would|will) (?:you|we|i)(?: please)?|(?:i|we)(?:'d"
    r"| would) like to|(?:i|we) (?:want to|wanna)|go ahead and|just|now)\b[ ,]*)+",
    re.I,
)
VERB = re.compile(r"^%s\b[ ,]*" % VERBS, re.I)
# "put mario kart on"
PUT = re.compile(r"^(?:put|turn|throw|get|fire|boot|pull|bring) (?!on\b|up\b)(.+?) (?:on|up)$", re.I)
SOME = re.compile(r"^(?:some|a (?:bit|little|round|game) of)\s+(?:the\s+)?", re.I)
KIND = re.compile(
    r"^(?:(?:up|on|me|us|the|a|an|my|some|this|that)\s+)*(movie|film|show|tv show|series|game|app)\b(?:\s+(?:called"
    r"|named))?[ ,:]+(?!of\b)",
    re.I,
)
TAIL = re.compile(
    r"[ ,]+(?:please|now|for me|for us|on the tv|on tv|on the (?:batocera|box|big screen)"
    r"|(?:to be )?ready(?: to go)?|thanks|thank you)[.!?]*$",
    re.I,
)
KIND_TAIL = re.compile(r"[ ,]+(?:the )?(movie|film|show|tv show|series|game)$", re.I)
EPISODE = [
    re.compile(p, re.I)
    for p in (
        r"[ ,]*\b(?:season|staffel|temporada|saison) (\w+)[ ,]*(?:(?:and|und|y|et) )?(?:episode|folge|episodio"
        r"|cap[ií]tulo|[ée]pisode) (\w+)\b(?: of\b)?",
        r"[ ,]*\bs(\d{1,2}) ?e(\d{1,3})\b(?: of\b)?",
    )
]
CROSS = re.compile(r"^(.+?)[ ,]+(\d{1,2})x(\d{1,3})$", re.I)
SEASON = re.compile(r"[ ,]+(?:season|staffel|temporada|saison) (\w+)$", re.I)
YEAR = re.compile(r"[ ,]+(?:from |of )?\(?((?:19|20)\d\d)\)?$", re.I)
ELSEWHERE = re.compile(r"^(.+?) on (?:the|my|a) (.+)$", re.I)


def plain(text):
    """lower case, no accents, no signs, one space between words"""
    text = (
        unicodedata.normalize("NFKD", text.replace("&", " and ").replace("\u2019", "'"))
        .encode("ascii", "ignore")
        .decode()
        .lower()
    )
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"(?<=\w)'(?=\w)", "", text)).strip()


def words(text):
    """the words of a title as they are compared: two, II and 2 are the same"""
    found = plain(text).split()
    if any(w in SHORT for w in found): found = " ".join(SHORT.get(w, w) for w in found).split()
    return [NUMBERS.get(w) or (ROMAN.get(w) if i else None) or SAME.get(w) or w for i, w in enumerate(found)]


def number(word):
    """a number that was said, or None"""
    word = NUMBERS.get(word.lower(), str(SPOKEN.get(word.lower(), word)))
    return int(word) if word.isdecimal() else None


class Wish:
    """What somebody wants, taken apart. `ways` are the names to look for, the most literal one first: "Open Range" is a
    film and "open Dune" is not, so every reading is looked up and the titles decide. For the same reason a word like
    "show" only says what comes first: "The Truman Show" is a film. Only a named episode leaves films and games out.
    want: the kind that was named in front ("the movie dune"). hint: the one that was named behind ("dune movie"), which
    may belong to the title. system: "on the gamecube"; it holds for the ways in `within`"""

    def __init__(self, said):
        self.said = re.sub(r"\s+", " ", said).strip(" .!?,")[:120]
        self.want = self.hint = self.season = self.episode = self.system = self.year = None
        self.only_shows, self.ways, self.within = False, [], set()
        text = self.said
        for pattern in EPISODE:
            hit = pattern.search(text)
            if hit and number(hit[1]) is not None and number(hit[2]) is not None and plain(pattern.sub("", text)):
                self.season, self.episode, self.want, self.only_shows = number(hit[1]), number(hit[2]), "show", True
                text = (text[:hit.start()] + " " + text[hit.end():]).strip(" ,"); break
        self._add(text)
        text = self._shorten(text, LEAD, TAIL)
        if hit := PUT.search(text): text = hit[1]; self._add(text)
        if plain(after := VERB.sub("", text)) and after != text: text = after; self._add(text)
        text = self._shorten(text, TAIL)
        text = self._shorten(text, SOME)
        if self.season is None and (hit := CROSS.search(text)):
            self.season, self.episode = int(hit[2]), int(hit[3]); text = hit[1]; self._add(text)
        if self.season is None and (hit := SEASON.search(text)) and number(hit[1]) is not None:
            self.season, self.episode = number(hit[1]), 1; text = text[:hit.start()]; self._add(text)
        if (hit := KIND.search(text)) and plain(text[hit.end() :]):
            self.want = self.want or KINDS[hit[1].lower()]
            text = text[hit.end() :]
            self._add(text)
        if (hit := KIND_TAIL.search(text)) and plain(text[: hit.start()]):
            self.hint = KINDS[hit[1].lower()]
            self._add(text[: hit.start()])
        name, system = split_system(text)
        if system: self.system = system; self._add(name); self.within = {name}; text = name
        elif hit := ELSEWHERE.search(text): self._add(hit[1])
        hit = YEAR.search(text)
        if hit and plain(text[:hit.start()]): self.year = int(hit[1]); self._add(text[:hit.start()])

    def _shorten(self, text, *patterns):
        """without what the patterns take off, as often as they do; each stage is a way of its own"""
        while True:
            shorter = text
            for p in patterns: shorter = p.sub("", shorter)
            if shorter == text or not plain(shorter): return text
            text = shorter; self._add(text)

    def _add(self, text):
        text = text.strip(" .!?,")
        if text and plain(text) and text not in self.ways: self.ways.append(text)
        if (other := ALSO.get(plain(text))) and other not in self.ways: self.ways.append(other)


def split_system(text):
    """("mario kart", "gamecube") from "mario kart on the gamecube", else (text, None)"""
    hit = re.search(
        r"^(.+?)\s+(?:on|for|from|auf|für|en|para|sur|pour)\s+(?:(?:the|my|dem|der|die|den|la|el|mi|le|ma"
        r"|mon)\s+)?(.+)$",
        text,
        re.I,
    )
    if hit:
        said = plain(hit[2])
        for system, names in SYSTEMS.items():
            if said == system or said in [plain(n) for n in names]: return hit[1], system
    return text, None


def alike(a, b):
    """0 to 1: how well do two lists of words fit? a was said, b is a title"""
    if not a or not b: return 0.0
    if a == b: return 1.0
    joined_a, joined_b = "".join(a), "".join(b)
    if joined_a == joined_b: return 0.99
    main_a, main_b = [w for w in a if w not in SMALL] or a, [w for w in b if w not in SMALL] or b
    if main_a == main_b: return 0.98
    if len(joined_a) >= 4 and joined_a in joined_b:                 # "windwaker"
        starts = joined_b.startswith(joined_a) or "".join(main_b).startswith("".join(main_a))
        return min(0.95, (0.82 if starts else 0.76) + 0.12 * len(joined_a) / len(joined_b))
    hits, rest = 0.0, list(main_b)
    for i, w in enumerate(main_a):
        if w in rest: rest.remove(w); hits += 1; continue
        # still typing
        if i == len(main_a) - 1 and len(w) > 1 and (longer := next((r for r in rest if r.startswith(w)), None)):
            rest.remove(longer)
            hits += 0.92
            continue
        near = max(((close(w, r), r) for r in rest), default=(0, ""))
        if near[0] >= 0.72: rest.remove(near[1]); hits += near[0] * 0.95
    share = hits / len(main_a)
    if share < 0.66: return 0.0
    return 0.9 * share ** 2 * (0.85 + 0.15 * len(main_a) / max(len(main_b), len(main_a)))


def close(a, b):
    """0 to 1 for two words; 0 at once when they cannot be alike"""
    if len(a) < 4 or len(b) < 4 or abs(len(a) - len(b)) > 3 or a.isdigit() or b.isdigit(): return 0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() >= 0.72 and m.quick_ratio() >= 0.72 else 0


class Games:
    """the games of the box, ready to be looked through"""

    def __init__(self, games):
        self.games, self.by_id = [], {}
        self.systems = {g["system"] for g in games}
        # word -> numbers of the games that have it: most games need no look at all
        self.holding = {}
        for g in games:
            names = [words(g["name"])]
            self.by_id[g["id"]] = g
            for w in set(names[0]) | {"".join(names[0])}: self.holding.setdefault(w, set()).add(len(self.games))
            self.games.append((g, names[0]))

    def candidates(self, said):
        """the games that may fit at all"""
        main = [w for w in said if w not in SMALL] or said
        joined, votes = "".join(said), {}
        for w in main:
            hit = set(self.holding.get(w, ()))
            for known, where in self.holding.items():
                if known != w and (
                    len(w) > 1
                    and known.startswith(w)
                    or close(w, known) >= 0.72
                    or len(joined) >= 4
                    and joined in known
                ):
                    hit |= where
            for n in hit: votes[n] = votes.get(n, 0) + 1
        need = max(1, math.ceil(len(main) * 0.5))
        return [
            n
            for n, v in votes.items()
            if v >= need or any(joined in w for w in ("".join(self.games[n][1]),) if len(joined) >= 4)
        ]

    def look(self, keep, most=60):
        """what a filter lets through, when nothing was typed: favourites, then what is rated best"""
        return sorted(
            (g for g, _ in self.games if keep(g)),
            key=lambda g: (not g.get("favorite"), -g.get("rating", 0), g["name"].lower()),
        )[:most]

    def find(self, wish, most=8, keep=None):
        """[(score, game)], the best first. 94 is the very title. keep(game): those that a filter lets through"""
        best = {}
        for at, way in enumerate(wish.ways):
            said = words(way)
            for n in self.candidates(said):
                game, title = self.games[n]
                if keep and not keep(game): continue
                # a system that is not here leaves nothing out
                if way in wish.within and game["system"] != wish.system and wish.system in self.systems: continue
                fit = alike(said, title) - 0.004 * at               # the more was taken off, the less sure
                if at == 0 and fit >= 0.98: fit += EXACT
                if fit > best.get(n, 0): best[n] = fit
        found = []
        for n, fit in best.items():
            game = self.games[n][0]
            liked = (2 if game.get("favorite") else 0) + min(2, math.log2(1 + game.get("plays", 0)) / 2)
            system = 4 if wish.system and game["system"] == wish.system else 0
            found.append((round(fit * 94 + liked + system, 1), game))
        found.sort(key=lambda f: (-f[0], len(f[1]["name"]), f[1]["name"], f[1]["system"]))
        return [f for f in found[:most] if f[0] >= max(WEAK, found[0][0] - BEHIND)]


def rank_titles(wish, found, most=8):
    """[(score, title)] for films or shows. Each has name, original, year, votes and place, its lowest one in TMDb's
    answers"""
    out = []
    for t in found:
        fit = max(
            (
                alike(words(way), words(name)) - 0.004 * at
                for at, way in enumerate(wish.ways)
                for name in {t["name"], t.get("original") or t["name"]}
            ),
            default=0,
        )
        # TMDb knows other names, too
        if t.get("place", 9) < 3 and t.get("votes", 0) >= 500: fit = max(fit, (0.88, 0.7, 0.6)[t["place"]])
        # "Bring It On" is not "It"
        if wish.ways and any(words(wish.ways[0]) == words(name) for name in (t["name"], t.get("original") or "")):
            fit += EXACT
        # ten films have one name: the one people know
        known = min(18, 4.3 * math.log10(1 + t.get("votes", 0)))
        year = 8 if wish.year and t.get("year") == wish.year else 0
        out.append((round(max(fit, 0.3) * 78 + known + year, 1), t))
    out.sort(key=lambda f: -f[0])
    return out[:most]
