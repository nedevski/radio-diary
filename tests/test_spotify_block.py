"""While Spotify is blocked, nothing that the app does may send it a request."""

import httpx
import pytest

from app.clock import HOUR, now_ms
from app.deezer import DeezerClient
from app.links import apply_track
from app.spotify import SpotifyClient
from app.tracks import Track
from tests.helpers import add, songs

SPOTIFY_ID = "2nLtzopw4rPReszdYBJU6h"
LINK = f"https://open.spotify.com/track/{SPOTIFY_ID}"
DEEZER_TRACK = {
    "id": 7,
    "title": "Numb",
    "duration": 187,
    "isrc": "USWB10300474",
    "artist": {"name": "Linkin Park"},
    "album": {"title": "Meteora"},
}


@pytest.fixture
def blocked(client, db, monkeypatch):
    """The end of a block from before the app was started, and the requests sent to Spotify."""
    ends_at = now_ms() + 10 * HOUR
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO spotify_blocks (client_id, started_at, ends_at) VALUES ('id', 1, ?)",
            (ends_at,),
        )
    requests = []

    def spotify(request):
        requests.append(request)
        return httpx.Response(500)

    def deezer(request):
        found = {"data": [DEEZER_TRACK]} if "search" in request.url.path else DEEZER_TRACK
        return httpx.Response(200, json=found)

    def client_for(handle):
        return httpx.Client(transport=httpx.MockTransport(handle))

    state = client.app.state
    state.matcher.spotify = SpotifyClient("id", "secret", client_for(spotify), db)
    monkeypatch.setattr(state.deezer, "_http", DeezerClient(client_for(deezer))._http)
    yield ends_at
    assert requests == []


def suggestions(client, **params):
    return client.get("/api/admin/names/1/suggestions", params=params).json()


def test_suggestions_are_only_from_deezer(client, db, blocked):
    add(db, "LINKIN PARK", "NUMB")
    for params in ({}, {"q": "numb"}):
        found = suggestions(client, **params)
        assert [entry["deezer_id"] for entry in found["suggestions"]] == [7]
        assert (found["problems"], found["spotify_blocked_until"]) == ([], blocked)


def test_a_pasted_link_finds_nothing(client, db, blocked):
    add(db, "LINKIN PARK", "NUMB")
    found = suggestions(client, q=LINK)
    assert (found["suggestions"], found["spotify_blocked_until"]) == ([], blocked)


def test_saving_by_hand(client, db, blocked):
    add(db, "LINKIN PARK", "NUMB")
    address = "/api/admin/names/1/track"
    assert client.put(address, json={"spotify_id": SPOTIFY_ID}).status_code == 503
    assert songs(db)[0]["match_status"] == "pending"
    assert client.put(address, json={"deezer_id": 7}).status_code == 200
    assert (songs(db)[0]["deezer_id"], songs(db)[0]["spotify_id"]) == (7, None)


def test_opening_or_playing_a_song(client, db, blocked):
    song_id = add(db, "LINKIN PARK", "NUMB")
    with db.transaction() as conn:
        found = Track(None, ("Linkin Park",), "Numb", "USWB10300474", deezer_id=7)
        apply_track(conn, song_id, found, "matched")
    answer = client.post(f"/api/songs/{song_id}/spotify").json()
    assert (answer["song"]["spotify_id"], answer["available"]) == (None, False)


def test_background_lookups(client, db, blocked):
    add(db, "LINKIN PARK", "NUMB")
    matcher = client.app.state.matcher
    while matcher.match_next() is not None:
        pass
    assert (songs(db)[0]["deezer_id"], songs(db)[0]["spotify_id"]) == (7, None)


def test_status_has_the_end(client, blocked):
    assert client.get("/api/status").json()["spotify"]["blocked_until"] == blocked
