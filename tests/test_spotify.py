import httpx
import pytest

from app import spotify
from app.spotify import KeysRejected, RateLimited, SpotifyClient, SpotifyError, parse_track_link
from app.tracks import Track

TRACK = {
    "id": "2nLtzopw4rPReszdYBJU6h",
    "name": "Numb",
    "artists": [{"name": "Linkin Park"}],
    "external_ids": {"isrc": "uswb10300474"},
    "album": {
        "images": [
            {"url": "big", "width": 640},
            {"url": "medium", "width": 300},
            {"url": "small", "width": 64},
        ]
    },
}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(spotify, "SECONDS_BETWEEN_CALLS", 0)


@pytest.mark.parametrize(
    ("widths", "chosen"),
    [([640, 300, 64], 300), ([640, 64], 640), ([64, 160], 160), ([None], None)],
)
def test_cover_size(widths, chosen):
    assert spotify.cover([{"url": width, "width": width} for width in widths]) == chosen
    assert spotify.cover([]) is None


def client(*answers):
    """A client that gets a token and then these answers."""
    requests, answers = [], list(answers)

    def handle(request):
        requests.append(request)
        if request.url.host == "accounts.spotify.com":
            return httpx.Response(200, json={"access_token": f"t{len(requests)}"})
        return answers.pop(0)

    http = httpx.Client(transport=httpx.MockTransport(handle))
    return SpotifyClient("id", "secret", http), requests


def test_search():
    api, requests = client(
        httpx.Response(200, json={"tracks": {"items": [TRACK, None]}}),
        httpx.Response(200, json={"tracks": {"items": []}}),
    )
    assert api.search("Linkin Park & Numb") == [
        Track(TRACK["id"], ("Linkin Park",), "Numb", "USWB10300474", "medium")
    ]
    assert api.search("x") == []
    assert len(requests) == 3  # one token for both searches
    assert requests[1].url.params["q"] == "Linkin Park & Numb"
    assert requests[1].headers["authorization"] == "Bearer t1"


def test_track():
    api, _ = client(httpx.Response(200, json=TRACK), httpx.Response(404))
    assert api.track("x").title == "Numb"
    assert api.track("x") is None


def test_expired_token_is_replaced_once():
    api, requests = client(httpx.Response(401), httpx.Response(200, json=TRACK))
    assert api.track("x")
    assert requests[-1].headers["authorization"] == "Bearer t3"
    api, _ = client(httpx.Response(401), httpx.Response(401))
    with pytest.raises(KeysRejected):
        api.track("x")


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (httpx.Response(429, headers={"retry-after": "42"}), RateLimited),
        (httpx.Response(429), RateLimited),
        (httpx.Response(403), KeysRejected),
        (httpx.Response(500), SpotifyError),
        (httpx.Response(200, text="<html>"), SpotifyError),
        (httpx.Response(418), SpotifyError),
    ],
)
def test_errors(answer, error):
    api, _ = client(answer)
    with pytest.raises(error) as caught:
        api.search("x")
    assert type(caught.value) is error
    if answer.headers.get("retry-after"):
        assert caught.value.seconds == 42


def test_no_calls_while_spotify_asked_to_wait(monkeypatch):
    api, requests = client(
        httpx.Response(429, headers={"retry-after": "42"}), httpx.Response(200, json=TRACK)
    )
    with pytest.raises(RateLimited):
        api.search("x")
    with pytest.raises(RateLimited) as caught:
        api.track("x")
    assert caught.value.seconds == 42
    assert len(requests) == 2  # the token and the first search
    now = spotify.time.time()
    monkeypatch.setattr(spotify.time, "time", lambda: now + 43)
    assert api.track("x").title == "Numb"


def test_rejected_keys():
    http = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(400)))
    wrong, missing = SpotifyClient("id", "wrong", http), SpotifyClient("", "", http)
    with pytest.raises(KeysRejected, match="SPOTIFY_CLIENT_SECRET"):
        wrong.search("x")
    with pytest.raises(KeysRejected, match="not set"):
        missing.search("x")


def test_unreachable():
    def fail(request):
        raise httpx.ConnectError("no network")

    http = httpx.Client(transport=httpx.MockTransport(fail))
    api = SpotifyClient("id", "secret", http)
    with pytest.raises(SpotifyError, match="cannot be reached"):
        api.search("x")


def test_calls_are_spaced_out(monkeypatch):
    waits = []
    monkeypatch.setattr(spotify, "SECONDS_BETWEEN_CALLS", 1.0)
    monkeypatch.setattr(spotify.time, "sleep", waits.append)
    api, _ = client(httpx.Response(200, json=TRACK), httpx.Response(200, json=TRACK))
    api.track("x")
    api.track("x")
    assert len(waits) == 3
    assert all(0.9 < wait <= 1 for wait in waits[1:])


@pytest.mark.parametrize(
    "link",
    [
        "https://open.spotify.com/track/2nLtzopw4rPReszdYBJU6h",
        " https://open.spotify.com/intl-de/track/2nLtzopw4rPReszdYBJU6h?si=abc ",
        "spotify:track:2nLtzopw4rPReszdYBJU6h",
        "2nLtzopw4rPReszdYBJU6h",
    ],
)
def test_track_links(link):
    assert parse_track_link(link) == "2nLtzopw4rPReszdYBJU6h"


@pytest.mark.parametrize(
    "link",
    [
        "",
        "https://open.spotify.com/album/2nLtzopw4rPReszdYBJU6h",
        "https://evil.example/track/2nLtzopw4rPReszdYBJU6h",
        "https://open.spotify.com/track/short",
    ],
)
def test_other_links(link):
    assert parse_track_link(link) is None


def test_unreadable_tracks_are_left_out():
    bad = [TRACK | {"name": None}, TRACK | {"artists": []}, {"id": "x"}, "text"]
    api, _ = client(
        httpx.Response(200, json={"tracks": {"items": [*bad, TRACK]}}),
        httpx.Response(200, json={"tracks": None}),
        httpx.Response(200, json=bad[0]),
    )
    assert [track.title for track in api.search("x")] == ["Numb"]
    assert api.search("x") == []
    assert api.track("x") is None


def test_the_wait_is_remembered_after_a_restart(db, monkeypatch):
    now = 1000.0
    monkeypatch.setattr(spotify.time, "time", lambda: now)
    calls = []

    def handle(request):
        calls.append(request)
        if request.url.host == "accounts.spotify.com":
            return httpx.Response(200, json={"access_token": "t"})
        if len(calls) == 2:
            error = {"status": 429, "message": "Too many requests", "reason": "QUOTA_EXCEEDED"}
            return httpx.Response(429, headers={"retry-after": "68967"}, json={"error": error})
        return httpx.Response(200, json={"tracks": {"items": [TRACK]}})

    def start(client_id="id"):
        return SpotifyClient(
            client_id, "secret", httpx.Client(transport=httpx.MockTransport(handle)), db
        )

    api = start()
    with pytest.raises(RateLimited):
        api.search("x")
    now += 68966
    api = start()
    with pytest.raises(RateLimited) as waiting:
        api.search("x")
    assert waiting.value.seconds == 1
    assert len(calls) == 2  # Spotify was not called again
    assert start("other keys").search("x")  # they have their own limit
    now += 1
    assert start().search("x")
    with db.connect() as conn:
        [block] = conn.execute("SELECT * FROM spotify_blocks").fetchall()
        assert (block["started_at"], block["ends_at"]) == (1_000_000, 69_967_000)
        assert (block["reason"], block["requests"]) == ("QUOTA_EXCEEDED", 1)
        # Only the requests that were sent, without the ones for a token
        assert conn.execute("SELECT sum(requests) FROM external_requests").fetchone()[0] == 3


@pytest.mark.parametrize("body", ["", "text", "[]", '{"error": "x"}', '{"error": {"status": 429}}'])
def test_a_block_without_a_reason(body):
    api, _ = client(httpx.Response(429, text=body))
    with pytest.raises(RateLimited) as caught:
        api.search("x")
    assert caught.value.seconds == 60
    assert api.blocked_until is not None
