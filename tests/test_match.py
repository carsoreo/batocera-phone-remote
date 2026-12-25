import json, os, time
import pytest
import match

NAMES = [
    ("The Legend of Zelda: The Wind Waker", "gamecube"),
    ("The Legend of Zelda", "nes"),
    ("Mario Kart: Double Dash!!", "gamecube"),
    ("Mario Kart 64", "n64"),
    ("Super Mario Kart", "snes"),
    ("Mario Party 5", "gamecube"),
    ("Mario Party 6", "gamecube"),
    ("Final Fantasy II", "snes"),
    ("Final Fantasy III", "snes"),
    ("Super Smash Bros. Melee", "gamecube"),
    ("Pokémon Emerald", "gba"),
    ("Star Fox 64", "n64"),
    ("Sonic & Knuckles", "megadrive"),
    ("Tetris", "gb"),
    ("Tetris", "nes"),
    ("Luigi's Mansion", "gamecube"),
    ("X", "gb"),
    ("Ape Escape", "psx"),
    ("Guitar Hero II", "ps2"),
    ("Guitar Hero III: Legends of Rock", "wii"),
    ("Castlevania: Symphony of the Night", "psx"),
    ("Grand Theft Auto: San Andreas", "ps2"),
    ("4x4 Evolution", "dreamcast"),
]
GAMES = match.Games(
    [
        {"id": str(i), "name": n, "system": s, "path": "/%d" % i, "favorite": False, "plays": 0}
        for i, (n, s) in enumerate(NAMES)
    ]
)


def first(said):
    found = GAMES.find(match.Wish(said))
    return (found[0][1]["name"], found[0][1]["system"]) if found else None


@pytest.mark.parametrize(
    "said, name",
    [
        ("wind waker", "The Legend of Zelda: The Wind Waker"),
        ("windwaker", "The Legend of Zelda: The Wind Waker"),
        ("Hey, open the wind waker please", "The Legend of Zelda: The Wind Waker"),
        ("the legend of zelda", "The Legend of Zelda"),
        ("get mario party six ready", "Mario Party 6"),
        ("mario party 5", "Mario Party 5"),
        ("final fantasy two", "Final Fantasy II"),
        ("Final Fantasy 3", "Final Fantasy III"),
        ("play the game melee", "Super Smash Bros. Melee"),
        ("pokemon emrald", "Pokémon Emerald"),
        ("starfox 64", "Star Fox 64"),
        ("sonic and knuckles", "Sonic & Knuckles"),
        ("luigis mansion", "Luigi's Mansion"),
        ("can you start guitar hero three for me", "Guitar Hero III: Legends of Rock"),
        ("double dash", "Mario Kart: Double Dash!!"),
        ("castlevania symphony of the nite", "Castlevania: Symphony of the Night"),
        ("x", "X"),
        ("put mario kart on", "Mario Kart 64"),
        ("play some tetris", "Tetris"),
        ("can we play tetris", "Tetris"),
        ("I would like to play tetris", "Tetris"),
        ("gta san andreas", "Grand Theft Auto: San Andreas"),
        ("tetris on the switch", "Tetris"),
        ("4x4 evolution", "4x4 Evolution"),
        ("symphony of the ni", "Castlevania: Symphony of the Night"),
    ],
)
def test_finds(said, name):
    assert first(said)[0] == name


@pytest.mark.parametrize(
    "said, system",
    [
        ("tetris on the nes", "nes"),
        ("tetris on game boy", "gb"),
        ("open tetris for the gameboy please", "gb"),
        ("mario kart on nintendo 64", "n64"),
        ("mario kart on the gamecube", "gamecube"),
    ],
)
def test_system(said, system):
    assert first(said)[1] == system


@pytest.mark.parametrize("said", ["inception", "the bear", "qqqq", "", "..."])
def test_nothing(said): assert not [f for f in GAMES.find(match.Wish(said)) if f[0] > 60]


@pytest.mark.parametrize(
    "said, way",
    [
        ("open dune", "dune"),
        ("Open Range", "Open Range"),
        ("watch the movie The Game", "The Game"),
        ("put on Ready Player One", "Ready Player One"),
        ("play misty for me", "play misty for me"),
        ("get dune ready", "dune"),
        ("Hey, open this movie: Alien", "Alien"),
        ("the bear season two episode 3", "the bear"),
        ("severance s1e4", "severance"),
        ("dune from 1984", "dune"),
        ("now you see me", "now you see me"),
        ("can you put on the big short on the tv please", "the big short"),
        ("play the office season 2", "the office"),
        ("season 2 episode 3 of The Office", "the office"),
        ("play Open Season 2", "Open Season 2"),
        ("The Truman Show", "The Truman Show"),
        ("severance 1x4", "severance"),
        ("put the big short on", "the big short"),
        ("Fiddler on the Roof", "Fiddler on the Roof"),
    ],
)
def test_ways(said, way):
    assert way.lower() in [w.lower() for w in match.Wish(said).ways]


def test_kinds():
    w = match.Wish("play the bear season two episode three")
    assert (w.want, w.season, w.episode, w.only_shows) == ("show", 2, 3, True)
    w = match.Wish("severance 1x4"); assert (w.season, w.episode, w.only_shows) == (1, 4, False)
    assert (
        match.Wish("open the movie dune").want == "movie"
        and match.Wish("open the game doom").want == "game"
        and match.Wish("dune movie").hint == "movie"
        and match.Wish("dune").want is None
    )
    for title in (
        "The Truman Show",
        "Best in Show",
        "Game of Thrones",
        "play Game of Thrones",
        "Squid Game",
        "4x4 Evolution",
        "Open Season 2",
    ):
        w = match.Wish(title)
        assert w.want is None and not w.only_shows, title
    assert (
        match.Wish("dune 1984").year == 1984 and match.Wish("1917").year is None and "1917" in match.Wish("1917").ways
    )


def film(name, year, votes, place=9):
    return {"name": name, "original": name, "year": year, "votes": votes, "place": place}


def test_films():
    found = [
        film("Dune: Part Two", 2024, 7000),
        film("Dune", 1984, 3000),
        film("Dune", 2021, 14000),
        film("Dune Drifter", 2020, 100),
    ]
    assert match.rank_titles(match.Wish("open dune"), found)[0][1]["year"] == 2021
    assert match.rank_titles(match.Wish("dune 1984"), found)[0][1]["year"] == 1984
    assert match.rank_titles(match.Wish("dune part 2"), found)[0][1]["year"] == 2024
    both = [film("Range", 2015, 3), film("Open Range", 2003, 1200)]
    assert match.rank_titles(match.Wish("Open Range"), both)[0][1]["name"] == "Open Range"


def test_word_for_word_comes_first():
    assert (
        match.rank_titles(match.Wish("Bring It On"), [film("It", 2017, 20000, 0), film("Bring It On", 2000, 3500, 1)])[
            0
        ][1]["name"]
        == "Bring It On"
    )
    assert (
        "out" not in match.Wish("play Get Out").ways
        and match.rank_titles(
            match.Wish("Just Friends"), [film("Friends", 1994, 9000, 0), film("Just Friends", 2005, 1500)]
        )[0][1]["name"]
        == "Just Friends"
    )


def test_the_name_tmdb_knows():
    assert match.Wish("play Seven").ways == ["play Seven", "Seven", "se7en"]
    found = [film("Se7en", 1995, 22000, 0)] + [film("Seven", 2000 + i, 5, i + 1) for i in range(9)]
    assert match.rank_titles(match.Wish("play Seven"), found)[0][1]["name"] == "Se7en"


def test_never_fails():
    for said in (
        "\U0001f3ae",
        "'",
        "a" * 5000,
        "season",
        "season one",
        "s1e1",
        "play",
        "on the nes",
        "é",
        "movie",
        "the movie",
        "open the game",
        "\x00",
        "x on x on x",
    ):
        GAMES.find(match.Wish(said))


REAL = os.path.join(os.path.dirname(__file__), "real", "games.json")


@pytest.mark.skipif(not os.path.exists(REAL), reason="no list of a real box")
def test_real_list():
    """of these games the ones that the list has, and quickly"""
    with open(REAL, encoding="utf-8") as f: list_ = match.Games(json.load(f))
    worst, there = 0, {g["name"] for g, _ in list_.games}
    for said, name in (
        ("wind waker", "The Legend of Zelda: The Wind Waker"),
        ("mario kart double dash", "Mario Kart: Double Dash!!"),
        ("super smash brothers melee", "Super Smash Bros. Melee"),
        ("luigis mansion", "Luigi's Mansion"),
        ("open super mario world", "Super Mario World"),
        ("goldeneye", "GoldenEye 007"),
        ("castlevania symphony of the night", "Castlevania - Symphony of the Night"),
        ("guitar hero 3", "Guitar Hero III: Legends of Rock"),
    ):
        if name not in there: continue
        began = time.perf_counter()
        found = list_.find(match.Wish(said))
        worst = max(worst, time.perf_counter() - began)
        assert found and found[0][1]["name"] == name, (said, [(s, g["name"], g["system"]) for s, g in found[:4]])
    assert worst < 1, worst


@pytest.mark.parametrize(
    "said, way, season, system",
    [
        ("The Bear Staffel 2 Folge 3", "The Bear", (2, 3), None),
        ("The Bear temporada 2 episodio 3", "The Bear", (2, 3), None),
        ("The Bear, temporada 2, capítulo 3", "The Bear", (2, 3), None),
        ("The Bear saison 2 épisode 3", "The Bear", (2, 3), None),
        ("Dark Staffel 2", "Dark", (2, 1), None),
        ("Tetris auf dem Game Boy", "Tetris", (None, None), "gb"),
        ("Tetris en la Game Boy", "Tetris", (None, None), "gb"),
        ("Tetris sur la Game Boy", "Tetris", (None, None), "gb"),
        ("Spiele Zelda", "Zelda", (None, None), None),
        ("öffne Dune", "Dune", (None, None), None),
        ("joue à Tetris", "Tetris", (None, None), None),
    ],
)
def test_other_languages(said, way, season, system):
    w = match.Wish(said)
    assert way in w.ways and (w.season, w.episode) == season and w.system == system


def test_words_of_other_languages_in_a_title():
    assert (
        match.Wish("Lance").ways == ["Lance"]
        and "Spiel" in match.Wish("Spiel").ways
        and match.Wish("Pokemon Rouge").ways[0] == "Pokemon Rouge"
        and match.Wish("Lance Armstrong").ways[0] == "Lance Armstrong"
    )
