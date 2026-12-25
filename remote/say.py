"""What the phone reads, in its own language. All of it is in words/, a file for each language: "page" for the page,
"box" for what the box says to it. Another language is another file, with the same names in it; what it leaves out is
said in English."""
import json
import os

WORDS = {}
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "words")
for _name in sorted(os.listdir(FOLDER)):
    if _name.endswith(".json"):
        with open(os.path.join(FOLDER, _name), encoding="utf-8") as _f: WORDS[_name[:-5]] = json.load(_f)
EN = WORDS["en"]
# another language is asked for by its own short name
TMDB = {"en": "en-US", "de": "de-DE", "es": "es-ES", "fr": "fr-FR"}


class Say(str):
    """an English sentence that knows which one it is: Say("starting_it", name="Tetris"). It is put in the phone's
    language on its way out"""
    def __new__(cls, key, **more):
        it = super().__new__(cls, EN["box"][key].format(**more)); it.key, it.more = key, more; return it

    def told(self, language):
        return (
            WORDS[language]["box"]
            .get(self.key, EN["box"][self.key])
            .format(**{k: tell(v, language) for k, v in self.more.items()})
        )


def tell(said, language):
    """an answer with every sentence of ours in it in that language"""
    if isinstance(said, Say): return said.told(language)
    if isinstance(said, dict): return {k: tell(v, language) for k, v in said.items()}
    return [tell(v, language) for v in said] if isinstance(said, (list, tuple)) else said


def ours(code):
    """"de" for "de", "de-AT" or "de_DE.UTF-8"; None when there is no file for it"""
    code = code.lower()[:2] if code[2:3] in ("", "-", "_") else ""; return code if code in WORDS else None


def language(wanted):
    """which of ours the phone likes best, from its Accept-Language: "de-AT,de;q=0.9,en;q=0.5" """
    best, liked = "en", 0.0
    for part in (wanted or "")[:200].split(","):
        name, _, much = part.partition(";q=")
        try: much = float(much or 1)
        except ValueError: continue
        name = name.strip().lower().split("-")[0]
        if name in WORDS and liked < much <= 1: best, liked = name, much
    return best


def at_tmdb(language): return TMDB.get(language, language)


def for_page(language):
    return "const WORDS = %s;\n" % json.dumps({"lang": language, **EN["page"], **WORDS[language]["page"]})
