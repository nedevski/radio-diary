import pytest

from app.search import EXACT, LOOSE, matcher
from tests.test_access import public_app, visiting  # noqa: F401 - fixtures
from tests.test_plays import START, fill, titles


@pytest.mark.parametrize(
    ("text", "name", "level"),
    [
        ("графа", "Grafa", EXACT),
        ("grafa", "ГРАФА", EXACT),
        ("gr", "ГРАФА", EXACT),
        ("щ", "ЩУРЦИТЕ", EXACT),
        ("beyonce", "BEYONCÉ", EXACT),
        ("acdc", "AC / DC", EXACT),
        ("ac/dc", "ACDC", EXACT),
        ("btr", "Б.Т.Р.", EXACT),
        ("u2", "U2", EXACT),
        ("lubov", "ЛЮБОВТА", LOOSE),
        ("lyubov", "ЛЮБОВТА", EXACT),
        ("shturcite", "ЩУРЦИТЕ", LOOSE),
        ("6turcite", "Shturtsite", LOOSE),
        ("мадона", "MADONNA", LOOSE),
        ("what", "What's Up", EXACT),
        ("maria", "МАРИЯ", LOOSE),
        ("love", "FLOWERS", None),
        ("donna", "MADONNA", None),
        ("yav", "AVICII", None),
        ("zz", "ZARA", None),
        ("zzzz", "ZARA", None),
        ("10", "100 години", EXACT),
        ("100", "10 години", None),
        ("?!", "What?!", None),
        ("  ", "A", None),
    ],
)
def test_matching(text, name, level):
    assert matcher(text)([name]) == level


def test_every_letter_on_the_way_matches():
    for word in ("щурците", "shturtsite", "мадонна"):
        for end in range(1, len(word) + 1):
            assert matcher(word[:end])(["ЩУРЦИТЕ", "MADONNA"]) == EXACT


@pytest.fixture
def songs(db, settings):
    names = [
        ("QUEEN", "VOGUE"),
        ("ABBA", "DANCING QUEEN"),
        ("ABBA", "DANCING QUEEN"),
        ("ГРАФА", "УТРЕ ОТНОВО"),
        ("GRAFA", "РЪКА"),
        ("КУИН", "НЕЩО"),
    ]
    plays = [(1, START + i, *name) for i, name in enumerate(names)]
    # Between the two plays of a song, as repeats in a row count once
    plays.insert(2, (1, START + 1, "X", "Y"))
    plays = [(1, START + i, *play[2:]) for i, play in enumerate(plays)]
    fill(db, settings, [*plays, (2, START, "QUEEN", "HIDDEN")])
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 2")
        conn.execute(
            """UPDATE songs SET artist = 'Queen, Guest', title = 'Something', main_artist = 'Queen',
                artist_key = 'queen' WHERE artist = 'КУИН'"""
        )


def test_suggestions(client, songs):
    found = client.get("/api/search?q=que").json()
    assert [artist["key"] for artist in found["artists"]] == ["queen"]
    # The most played first, and nothing from a deleted station
    assert found["songs"][0]["title"] == "DANCING QUEEN"
    assert {song["title"] for song in found["songs"]} == {"DANCING QUEEN", "VOGUE", "Something"}
    # The radio's spelling finds the matched artist
    assert client.get("/api/search?q=куи").json()["artists"][0]["key"] == "queen"
    assert client.get("/api/search?q=hidden").json() == {"artists": [], "songs": []}


def test_number_of_suggestions(client, db, settings):
    fill(db, settings, [(1, START + i, f"Same {i}", str(i) * 9) for i in range(9)])
    found = client.get("/api/search?q=same").json()
    assert (len(found["artists"]), len(found["songs"])) == (2, 5)


def test_search_in_the_song_list(client, songs):
    assert titles(client.get("/api/plays?q=grafa")) == ["РЪКА", "УТРЕ ОТНОВО"]
    assert titles(client.get("/api/plays?q=dancing abba")) == ["DANCING QUEEN"] * 2
    assert titles(client.get("/api/plays?q=куин")) == ["Something"]
    assert titles(client.get("/api/plays?q=nothing")) == []
    assert titles(client.get("/api/plays?q=grafa&day=2020-01-01")) == []
    page = client.get("/api/plays?q=grafa&limit=1").json()
    assert titles(client.get(f"/api/plays?q=grafa&before={page['next']}")) == ["УТРЕ ОТНОВО"]


def test_choose_an_artist_or_a_song(client, songs):
    response = client.get("/api/plays?artist=queen")
    assert titles(response) == ["Something", "VOGUE"]
    assert response.json()["chosen"].lower() == "queen"
    song = client.get("/api/search?q=dancing").json()["songs"][0]
    response = client.get(f"/api/plays?song={song['id']}")
    assert titles(response) == ["DANCING QUEEN"] * 2
    assert response.json()["chosen"] == "ABBA - DANCING QUEEN"
    assert client.get("/api/plays?artist=nobody").json() == {
        "plays": [],
        "next": None,
        "chosen": None,
    }
    assert client.get("/api/plays?song=x").status_code == 404


def test_length_of_the_text(client):
    for path in ("search", "plays"):
        assert client.get(f"/api/{path}?q=").status_code == 422
        assert client.get(f"/api/{path}?q={'a' * 101}").status_code == 422
    assert client.get("/api/search").status_code == 422


def test_visitors_can_search(visiting):  # noqa: F811
    assert visiting.get("/api/search?q=b").json()["songs"][0]["title"] == "B"
    assert "favourite" not in visiting.get("/api/search?q=b").json()["songs"][0]
    # Each text has its own cached answer
    assert len(visiting.get("/api/plays?q=b").json()["plays"]) == 1
    assert visiting.get("/api/plays?q=c").json()["plays"] == []
