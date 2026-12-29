import pytest

from tests.test_plays import DAY, START, fill


@pytest.fixture
def played(client, db, settings):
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
    assert first["station"] == "Station 2"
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
    assert 'src="static/song.js"' in client.get("/song?id=1").text
    assert 'src="static/favourites.js"' in client.get("/favourites").text
