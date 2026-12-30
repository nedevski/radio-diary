"""Matching by hand: suggestions from Spotify and Deezer, and saving Deezer songs."""

import json

import httpx
import pytest

from app.deezer import DeezerClient, DeezerError
from app.links import apply_track
from app.spotify import KeysRejected, RateLimited, SpotifyError
from app.tracks import Track
from tests.helpers import FIXTURES, FakeSpotify, add, songs, track

SAMPLES = json.loads((FIXTURES / "deezer.json").read_text(encoding="utf-8"))
DRAGON = SAMPLES["track"]
DRAGONS = SAMPLES["bruce dickinson tears of the dragon"]
SPOTIFY_ID = "2nLtzopw4rPReszdYBJU6h"


def deezer(answer):
    """A client that always gets this answer."""

    def handle(request):
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, httpx.Response) else httpx.Response(200, json=answer)

    return DeezerClient(httpx.Client(transport=httpx.MockTransport(handle)))


@pytest.fixture
def use(client, monkeypatch):
    """Set the answers of both services."""

    def use(spotify, deezer_answer):
        client.app.state.matcher.spotify = spotify
        monkeypatch.setattr(client.app.state.deezer, "_http", deezer(deezer_answer)._http)

    return use


def suggestions(client, **params):
    return client.get("/api/admin/names/1/suggestions", params=params).json()


def choose(client, **choice):
    return client.put("/api/admin/names/1/track", json=choice)


def test_deezer_answers():
    first = deezer(DRAGONS).search("x")[0]
    assert (first.id, first.artists, first.isrc) == (None, ("Bruce Dickinson",), "GBCUF9400020")
    found = deezer(DRAGON).track(1)
    assert (found.deezer_id, found.year, found.duration_s) == (DRAGON["id"], 2026, 384)
    assert found.cover_url.startswith("https://cdn-images.dzcdn.net/")
    guests = DRAGON | {"contributors": [{"name": "Bruce Dickinson"}, {"name": "Guest"}]}
    assert deezer(guests).track(1).artists == ("Bruce Dickinson", "Guest")
    assert deezer(SAMPLES["missing"]).track(1) is None


@pytest.mark.parametrize(
    "answer",
    [
        {"error": {"code": 4, "message": "Quota limit exceeded"}},
        {"error": {"code": 700, "message": "Service busy"}},
        httpx.Response(500),
        httpx.Response(200, text="<html>"),
        httpx.ConnectError("no network"),
    ],
)
def test_deezer_errors(answer):
    api = deezer(answer)
    with pytest.raises(DeezerError):
        api.search("x")


def test_suggestions_from_both(client, db, use):
    add(db, "IRON MAIDEN / BRUCE DICKINSON", "TEARS OF THE DRAGON")
    same = track("Bruce Dickinson", "Tears of the Dragon", "GBCUF9400020", SPOTIFY_ID)
    spotify = FakeSpotify([[track("Someone", "Else"), same]])
    use(spotify, DRAGONS)
    result = suggestions(client)
    assert result["search"] == "IRON MAIDEN BRUCE DICKINSON TEARS OF THE DRAGON"
    assert result["problems"] == []
    found = result["suggestions"]
    # The same recording is shown once, as the Spotify track, and bad results come last.
    assert [entry["isrc"] for entry in found].count("GBCUF9400020") == 1
    assert found[0]["spotify_id"] == SPOTIFY_ID
    assert found[1]["deezer_id"]
    assert found[1]["spotify_id"] is None
    assert found[-1]["title"] == "Else"
    assert len(spotify.searches) == 2


def test_other_search_text(client, db, use):
    add(db, "RADIO", "JINGLE")
    spotify = FakeSpotify([[track("Linkin Park", "Numb")]])
    use(spotify, DRAGONS)
    result = suggestions(client, q=" numb ")
    assert (result["search"], spotify.searches) == ("numb", ["numb"])
    assert result["suggestions"][0]["title"] == "Numb"  # in the order of the services


def test_pasted_link(client, db, use):
    class Catalogue(FakeSpotify):
        def track(self, track_id):
            return track("Linkin Park", "Numb", id=track_id) if track_id == SPOTIFY_ID else None

    add(db, "RADIO", "JINGLE")
    use(Catalogue(), DRAGONS)
    [found] = suggestions(client, q=f"https://open.spotify.com/track/{SPOTIFY_ID}")["suggestions"]
    assert (found["spotify_id"], found["title"]) == (SPOTIFY_ID, "Numb")
    unknown = suggestions(client, q="https://open.spotify.com/track/" + "x" * 22)
    assert unknown["suggestions"] == []


def test_one_service_fails(client, db, use):
    add(db, "BRUCE DICKINSON", "TEARS OF THE DRAGON")
    use(FakeSpotify([KeysRejected("the Spotify keys are not set in .env.")]), DRAGONS)
    result = suggestions(client)
    assert result["suggestions"]
    assert result["problems"] == ["The Spotify keys are not set in .env."]

    use(FakeSpotify([[track("Bruce Dickinson", "Tears")]]), httpx.ConnectError("no network"))
    result = suggestions(client)
    assert len(result["suggestions"]) == 1
    assert "Deezer cannot be reached" in result["problems"][0]
    assert client.get("/api/admin/names/99/suggestions").status_code == 404


def test_deezer_song_that_is_on_spotify(client, db, use, numbered_songs):
    add(db, "МЕЙДЪН", "ДРАКОН")
    same = track("Bruce Dickinson", "Tears of the Dragon", DRAGON["isrc"], SPOTIFY_ID)
    spotify = FakeSpotify([[track("Wrong", "Song", "OTHER"), same]])
    use(spotify, DRAGON)
    assert choose(client, deezer_id=DRAGON["id"]).json() == {"song_id": "1"}
    assert spotify.searches == ["isrc:GBCUF9400020"]
    [song] = songs(db)
    assert (song["spotify_id"], song["deezer_id"]) == (SPOTIFY_ID, DRAGON["id"])
    assert (song["isrc"], song["match_status"]) == (DRAGON["isrc"], "manual")


@pytest.mark.parametrize("answer", [[], KeysRejected("no keys")])
def test_deezer_song_that_is_not_on_spotify(client, db, use, answer):
    add(db, "МЕЙДЪН", "ДРАКОН")
    use(FakeSpotify([answer]), DRAGON)
    assert choose(client, deezer_id=DRAGON["id"]).status_code == 200
    [song] = songs(db)
    assert (song["spotify_id"], song["deezer_id"]) == (None, DRAGON["id"])
    assert (song["title"], song["isrc"]) == (DRAGON["title"], DRAGON["isrc"])
    assert song["cover_url"]


@pytest.mark.parametrize("error", [RateLimited(42), SpotifyError("down")])
def test_a_deezer_song_is_saved_if_spotify_cannot_answer(client, db, use, error):
    add(db, "МЕЙДЪН", "ДРАКОН")
    same = track("Bruce Dickinson", "Tears of the Dragon", DRAGON["isrc"], SPOTIFY_ID)
    spotify = FakeSpotify([error, [same]])
    use(spotify, DRAGON)
    assert choose(client, deezer_id=DRAGON["id"]).status_code == 200
    assert songs(db)[0]["spotify_id"] is None
    # The link is added later, and it stays a match by hand.
    client.app.state.matcher.match_next()
    [song] = songs(db)
    assert spotify.searches == ["isrc:GBCUF9400020"] * 2
    assert (song["spotify_id"], song["deezer_id"]) == (SPOTIFY_ID, DRAGON["id"])
    assert song["match_status"] == "manual"


def test_other_names_join_a_deezer_song(client, db, use, numbered_songs):
    """A song that is only on Deezer counts as identified."""
    add(db, "МЕЙДЪН", "ДРАКОН")
    use(FakeSpotify(), DRAGON)
    choose(client, deezer_id=DRAGON["id"])
    second = add(db, "BRUCE D", "THE DRAGON")
    third = add(db, "BRUCE", "TEARS")
    with db.transaction() as conn:
        # The second is the same song on Spotify, with another ISRC. The first gets its link.
        spotify = Track(SPOTIFY_ID, ("Bruce Dickinson",), "Tears of the Dragon", "OTHER")
        assert apply_track(conn, second, spotify, "matched") == "1"
        assert apply_track(conn, third, spotify, "matched") == "1"
    [song] = songs(db)
    assert (song["spotify_id"], song["deezer_id"]) == (SPOTIFY_ID, DRAGON["id"])
    assert (song["isrc"], song["match_status"]) == (DRAGON["isrc"], "manual")

    # Correcting one name leaves the others alone.
    use(FakeSpotify(), SAMPLES["track"] | {"id": 5, "title": "Other", "isrc": "NEW"})
    moved = choose(client, deezer_id=5).json()["song_id"]
    assert moved != 1
    assert len(client.get("/api/songs/1").json()["names"]) == 2
    # Removing the match forgets the Deezer song too.
    client.delete("/api/admin/names/1/track")
    song = next(song for song in songs(db) if song["id"] == moved)
    assert (song["deezer_id"], song["isrc"], song["artist"]) == (None, None, "МЕЙДЪН")
