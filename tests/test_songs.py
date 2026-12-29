import uuid

import pytest

from tests.test_plays import DAY, START, fill


@pytest.fixture
def played(client, db, settings, numbered_songs):
    fill(
        db,
        settings,
        [
            (1, START, "ЩУРЦИТЕ", "КЛЕТКА"),
            (1, START + DAY, "QUEEN", "INNUENDO"),
            (1, START + 2 * DAY, "ЩУРЦИТЕ", "КЛЕТКА"),
            (2, START + 3 * DAY, "Щурците", "Клетка!"),
            (3, START + 4 * DAY, "ЩУРЦИТЕ", "КЛЕТКА"),
        ],
    )
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 3")
    return client


def test_song(played):
    details = played.get("/api/songs/1").json()
    assert details["song"]["title"] == "КЛЕТКА"
    assert details["song"]["favourite"] is False
    assert details["stations"] == [
        {
            "id": 1,
            "name": "Station 1",
            "plays": 2,
            "first_played": START,
            "last_played": START + 2 * DAY,
        },
        {
            "id": 2,
            "name": "Station 2",
            "plays": 1,
            "first_played": START + 3 * DAY,
            "last_played": START + 3 * DAY,
        },
    ]
    assert details["names"] == [{"id": 1, "artist": "ЩУРЦИТЕ", "title": "КЛЕТКА", "plays": 3}]


def test_every_play_of_a_song(played):
    first = played.get("/api/plays?song=1&limit=2").json()
    assert [play["station"] for play in first["plays"]] == ["Station 2", "Station 1"]
    rest = played.get(f"/api/plays?song=1&limit=2&before={first['next']}").json()
    assert [play["started_at"] for play in rest["plays"]] == [START]
    assert rest["next"] is None


def test_favourites(played, db):
    assert played.get("/api/favourites").json() == {"favourites": []}
    for song in (1, 2):
        response = played.put(f"/api/songs/{song}/favourite", json={"favourite": True})
        assert response.json() == {"favourite": True}

    first, second = played.get("/api/favourites").json()["favourites"]
    assert first["song"]["title"] == "КЛЕТКА"
    assert first["song"]["favourite"] is True
    assert (first["plays"], first["last_played"]) == (3, START + 3 * DAY)
    assert (first["station_id"], first["station"]) == (2, "Station 2")
    assert (second["plays"], second["station"]) == (1, "Station 1")
    assert played.get("/api/plays?song=2").json()["plays"][0]["song"]["favourite"] is True

    # A favourite stays in the list when the only station that played it is deleted.
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 1")
    second = played.get("/api/favourites").json()["favourites"][1]
    assert (second["plays"], second["last_played"], second["station"]) == (0, None, None)

    played.put("/api/songs/2/favourite", json={"favourite": False})
    assert len(played.get("/api/favourites").json()["favourites"]) == 1


def test_unknown_song(client):
    assert client.get("/api/songs/9").status_code == 404
    assert client.put("/api/songs/9/favourite", json={"favourite": True}).status_code == 404
    assert client.put("/api/songs/9/favourite", json={}).status_code == 422


def test_changes_need_the_login(anonymous):
    response = anonymous.put("/api/songs/1/favourite", json={"favourite": True})
    assert response.status_code == 401


def test_pages(client):
    for address in ("/song/01a2c29b-57f0-70e7-a45e-52fc643c25c9", "/song?id=1"):
        assert 'src="static/song.js"' in client.get(address).text
    assert '<base href="../" />' in client.get("/song/1").text
    assert 'src="static/favourites.js"' in client.get("/favourites").text


def test_song_ids(client, db, settings):
    fill(db, settings, [(1, START + i, "A", f"{i}") for i in range(3)])
    plays = client.get("/api/plays").json()["plays"]
    ids = [play["song"]["id"] for play in reversed(plays)]
    assert all(uuid.UUID(song).version == 7 for song in ids)
    assert ids == sorted(ids)  # in the order they were added
    assert client.get(f"/api/songs/{ids[1]}").json()["song"]["title"] == "1"


@pytest.mark.parametrize("bad", ["1", "9" * 30, "x", "%00", "ж"])
def test_bad_song_ids(client, bad):
    for path in (f"songs/{bad}", f"plays?song={bad}", f"stats?song={bad}"):
        response = client.get(f"/api/{path}")
        assert response.status_code == 404
        assert "does not exist" in response.json()["detail"]


def test_numbers_that_are_too_large(client):
    huge = "9" * 30
    assert client.get(f"/api/plays?station={huge}").status_code == 404
    for method, path in (
        ("GET", f"names/{huge}/suggestions"),
        ("DELETE", f"names/{huge}/track"),
        ("DELETE", f"stations/{huge}"),
    ):
        response = client.request(method, f"/api/admin/{path}")
        assert response.status_code == 422
        assert response.json() == {"detail": "Something in this request is not valid"}
