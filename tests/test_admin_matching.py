import pytest

from app.clock import HOUR, now_ms
from app.spotify import RateLimited
from app.tracks import Track
from tests.helpers import DAY, START, FakeSpotify, add, fill, songs, track

RIGHT = Track("2nLtzopw4rPReszdYBJU6h", ("Linkin Park",), "Numb", "USWB10300474", "cover")


class Catalogue(FakeSpotify):
    """Knows one track by its link."""

    def __init__(self, track=RIGHT):
        super().__init__()
        self.found = track

    def track(self, track_id):
        assert track_id == RIGHT.id
        if isinstance(self.found, Exception):
            raise self.found
        return self.found


@pytest.fixture
def matcher(client, db, settings, numbered_songs):
    """Three songs: one with two names and a wrong match, and two unmatched ones."""
    fill(
        db,
        settings,
        [
            (1, START, "ONE", "WRONG"),
            (1, START + 1, "TWO", "WRONG"),
            (1, START + 2, "RARE", "SONG"),
            (1, START + 3, "ЕЛ ЗЕТ", "КЪСНО Е"),
            (2, START + DAY, "ЕЛ ЗЕТ", "КЪСНО Е"),
        ],
    )
    with db.connect() as conn:
        conn.execute("UPDATE radio_names SET song_id = 1 WHERE id = 2")
        conn.execute("DELETE FROM songs WHERE id = 2")
        conn.execute("UPDATE songs SET match_status = 'unmatched', next_lookup_at = 9e15")
        conn.execute(
            """UPDATE songs SET match_status = 'matched', spotify_id = 'W', isrc = 'W',
                artist = 'One', title = 'Wrong', favorited_at = 5 WHERE id = 1"""
        )
    # The pages and the background thread share this object.
    matcher = client.app.state.matcher
    matcher.spotify = Catalogue()
    return matcher


def names(db):
    with db.connect() as conn:
        rows = conn.execute("SELECT id, song_id FROM radio_names ORDER BY id").fetchall()
    return {row["id"]: row["song_id"] for row in rows}


def link(client, name_id, **choice):
    choice = choice or {"spotify_id": RIGHT.id}
    return client.put(f"/api/admin/names/{name_id}/track", json=choice)


def unmatched(client, query=""):
    page = client.get(f"/api/admin/unmatched{query}").json()
    songs = [(e["song"]["title"], e["station_id"], e["plays"]) for e in page["songs"]]
    return songs, page["total"]


def test_unmatched_songs_by_station(client, db, matcher):
    # Station 2 comes first, but both play this song once, so it is listed there with 2 plays.
    late, rare = ("КЪСНО Е", 2, 2), ("SONG", 1, 1)
    assert unmatched(client) == ([late, rare], 2)
    assert unmatched(client, "?offset=1") == ([rare], 2)
    page = client.get("/api/admin/unmatched").json()
    assert [entry["name_id"] for entry in page["songs"]] == [4, 3]
    assert page["stations"] == [{"id": 2, "songs": 1}, {"id": 1, "songs": 2}]

    assert page["all"] == 2  # a song of two stations counts once

    # Only the songs and plays of one station
    assert unmatched(client, "?station=1") == ([rare, ("КЪСНО Е", 1, 1)], 2)
    assert unmatched(client, "?station=2") == ([("КЪСНО Е", 2, 1)], 1)
    assert unmatched(client, "?station=3") == ([], 0)
    assert client.get("/api/admin/unmatched?station=x").status_code == 422
    one = client.get("/api/admin/unmatched?station=2").json()
    assert (one["stations"], one["all"]) == (page["stations"], 2)


def test_pending_songs_are_listed_if_they_cannot_be_looked_up(client, db, matcher):
    with db.connect() as conn:
        conn.execute("UPDATE songs SET match_status = 'pending' WHERE id = 3")
    assert unmatched(client)[1] == 1
    matcher.spotify.blocked_until = now_ms() + 10 * HOUR
    assert unmatched(client)[1] == 2
    matcher.spotify.blocked_until = None
    matcher.spotify.configured = False
    assert unmatched(client)[1] == 2


def test_no_match_is_about_the_whole_song(client, db, matcher):
    with db.connect() as conn:
        conn.execute("UPDATE radio_names SET song_id = 3 WHERE id = 4")
        conn.execute("DELETE FROM songs WHERE id = 4")
    assert client.delete("/api/admin/names/4/track").json() == {"song_id": "3"}
    assert names(db) == {1: "1", 2: "1", 3: "3", 4: "3"}
    assert unmatched(client) == ([], 0)
    assert matcher.match_next() is None
    assert link(client, 4).json() == {"song_id": "3"}  # but it can still be matched


def test_link_an_unmatched_song(client, db, matcher):
    assert link(client, 3).json() == {"song_id": "3"}
    song = next(song for song in songs(db) if song["id"] == "3")
    assert (song["artist"], song["title"], song["isrc"]) == ("Linkin Park", "Numb", RIGHT.isrc)
    assert (song["match_status"], song["cover_url"]) == ("manual", "cover")
    assert unmatched(client)[1] == 1


def test_correct_one_name_of_a_matched_song(client, db, matcher):
    song_id = link(client, 2).json()["song_id"]
    assert names(db) == {1: "1", 2: song_id, 3: "3", 4: "4"}
    assert song_id not in ("1", "3", "4")
    details = client.get(f"/api/songs/{song_id}").json()
    assert details["song"]["title"] == "Numb"
    assert details["stations"][0]["plays"] == 1
    old = client.get("/api/songs/1").json()
    assert (old["song"]["title"], old["song"]["favourite"]) == ("Wrong", True)

    # The other name turns out to be the same song, so they are merged.
    assert link(client, 1).json() == {"song_id": song_id}
    assert names(db)[1] == song_id
    assert client.get("/api/songs/1").status_code == 404
    assert client.get(f"/api/songs/{song_id}").json()["song"]["favourite"] is True


def test_remove_a_match(client, db, matcher):
    song_id = client.delete("/api/admin/names/2/track").json()["song_id"]
    assert song_id != "1"
    # Alone in its song, so the song itself gets the radio's spelling back.
    assert client.delete("/api/admin/names/1/track").json() == {"song_id": "1"}
    for wanted, artist in (("1", "ONE"), (song_id, "TWO")):
        song = next(song for song in songs(db) if song["id"] == wanted)
        assert (song["artist"], song["title"]) == (artist, "WRONG")
        assert (song["spotify_id"], song["isrc"], song["match_status"]) == (None, None, "manual")
    assert matcher.match_next() is None  # it is not looked up again
    assert link(client, 2).json() == {"song_id": song_id}  # but can still be linked


def test_weak_matches_are_changed_for_all_names(client, db, matcher):
    def make_weak():
        with db.connect() as conn:
            conn.execute("UPDATE songs SET weak = 1, match_status = 'matched' WHERE id = 1")

    make_weak()
    assert link(client, 2).json() == {"song_id": "1"}
    song = client.get("/api/songs/1").json()["song"]
    assert (song["title"], song["state"]) == ("Numb", "complete")
    make_weak()
    assert link(client, 1).json() == {"song_id": "1"}  # the same track confirms it
    assert client.get("/api/songs/1").json()["song"]["state"] == "complete"
    make_weak()
    assert client.delete("/api/admin/names/2/track").json() == {"song_id": "1"}
    assert client.get("/api/songs/1").json()["song"]["state"] == "no_match"
    assert names(db)[1] == names(db)[2] == "1"


def test_link_errors(client, db, matcher):
    before = songs(db)
    for choice in ({"spotify_id": "x"}, {"deezer_id": 0}, {"spotify_id": RIGHT.id, "deezer_id": 1}):
        assert link(client, 3, **choice).status_code == 422
    assert link(client, 99).status_code == 404
    assert client.delete("/api/admin/names/99/track").status_code == 404
    matcher.spotify = Catalogue(None)
    assert link(client, 3).json()["detail"] == (
        "This song is no longer available. Choose another one."
    )
    matcher.spotify = Catalogue(RateLimited(42))
    response = link(client, 3)
    assert response.status_code == 503
    assert "wait 42 seconds" in response.json()["detail"]
    assert songs(db) == before


def test_aliases(client, db, matcher):
    add(db, "Ел Зет, Гост", "ДРУГА")
    with db.connect() as conn:
        conn.execute(
            "UPDATE songs SET match_status = 'unmatched', next_lookup_at = 9e15 WHERE id > 4"
        )
    alias = {"radio_artist": " ЕЛ ЗЕТ ", "search_artist": "LZ"}
    assert client.post("/api/admin/aliases", json=alias).json() == {"looked_up_again": 2}
    assert client.get("/api/admin/aliases").json() == {
        "aliases": [{"artist_key": "elzet", "radio_artist": "ЕЛ ЗЕТ", "search_artist": "LZ"}]
    }
    matcher.spotify = FakeSpotify([[track("LZ", "Късно е")], [track("LZ, Guest", "Друга")]])
    assert matcher.match_next() == matcher.match_next() == 0
    assert matcher.match_next() is None
    assert matcher.spotify.searches == ["LZ КЪСНО Е", "LZ ДРУГА"]

    alias["search_artist"] = "Elzet"  # saving again replaces it
    assert client.post("/api/admin/aliases", json=alias).json() == {"looked_up_again": 0}
    assert len(client.get("/api/admin/aliases").json()["aliases"]) == 1
    client.delete("/api/admin/aliases?artist_key=elzet")
    assert client.get("/api/admin/aliases").json() == {"aliases": []}


@pytest.mark.parametrize("names", [("", "LZ"), ("ЕЛ ЗЕТ", " "), ("...", "LZ")])
def test_invalid_alias(client, names):
    body = dict(zip(("radio_artist", "search_artist"), names, strict=True))
    assert client.post("/api/admin/aliases", json=body).status_code == 422


def test_health(client, db, matcher):
    now = now_ms()
    with db.connect() as conn:
        conn.executemany(
            """INSERT INTO sync_runs (station_id, ran_at, ok, gap_from, gap_to, error)
            VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1, now - 40 * 24 * HOUR, 1, 1, 2, None),  # too long ago
                (1, now - 5000, 1, 3, 4, None),
                (1, now - 4000, 1, 5, 6, None),
                (1, now - 3000, 0, None, None, "broken"),
            ],
        )
        conn.execute(
            "INSERT INTO stations (id, mount, name, sort_order) VALUES (3, 'M3', 'New', 9)"
        )
    second, first, new = client.get("/api/admin/health").json()["stations"]
    assert first == {
        "id": 1,
        "name": "Station 1",
        "active": True,
        "last_ok": now - 4000,
        "error": "broken",
        "failures": 1,
        "gaps": [{"from": 5, "to": 6}, {"from": 3, "to": 4}],
        "songs": 3,
        "matched": 1,
    }
    assert (second["songs"], second["matched"], second["last_ok"]) == (1, 0, None)
    assert (new["songs"], new["matched"], new["gaps"]) == (0, 0, [])
