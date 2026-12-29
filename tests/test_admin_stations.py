import pytest

from app.feed import Entry, FeedError
from tests.test_plays import START, fill, titles

ADMIN = "/api/admin/stations"


@pytest.fixture
def syncer(client):
    """The app's syncer, whose thread is not running. It counts the requested syncs."""
    syncer = client.app.state.syncer
    syncer.requested = 0

    def sync_soon():
        syncer.requested += 1

    syncer.sync_soon = sync_soon
    return syncer


def stations(client):
    return [
        (station["name"], station["mount"], station["active"])
        for station in client.get("/api/status").json()["stations"]
    ]


def add(client, name, mount):
    return client.post(ADMIN, json={"name": name, "mount": mount, "spotify_lookups": True})


def test_add_edit_pause_and_order(client, syncer):
    assert add(client, " Радио 1 ", " A_1 ").json() == {"restored": False}
    assert add(client, "Second", "B").status_code == 200
    assert syncer.requested == 2
    assert stations(client) == [("Радио 1", "A_1", True), ("Second", "B", True)]

    assert client.put(f"{ADMIN}/order", json={"ids": [2, 1]}).status_code == 200
    assert [station[0] for station in stations(client)] == ["Second", "Радио 1"]

    changed = {"name": "First", "mount": "C", "active": False, "spotify_lookups": True}
    assert client.put(f"{ADMIN}/1", json=changed).status_code == 200
    assert stations(client)[1] == ("First", "C", False)
    assert syncer.requested == 2
    assert client.put(f"{ADMIN}/1", json=changed | {"active": True}).status_code == 200
    assert syncer.requested == 3


@pytest.mark.parametrize("ids", [[], [1], [1, 1], [1, 2, 3]])
def test_order_must_have_every_station_once(client, syncer, ids):
    add(client, "1", "A")
    add(client, "2", "B")
    assert client.put(f"{ADMIN}/order", json={"ids": ids}).status_code == 409


def test_delete_keeps_the_history_and_adding_restores_it(client, syncer, db, settings):
    fill(db, settings, [(1, START, "A", "first"), (2, START, "A", "second")])
    body = {"name": "X", "mount": "M1", "active": False, "spotify_lookups": True}
    client.put(f"{ADMIN}/1", json=body)
    assert client.delete(f"{ADMIN}/1").status_code == 200
    assert [station[1] for station in stations(client)] == ["M2"]
    assert titles(client.get("/api/plays")) == ["second"]
    assert client.delete(f"{ADMIN}/1").status_code == 404

    assert add(client, "Back", "M1").json() == {"restored": True}
    assert stations(client)[-1] == ("Back", "M1", True)
    assert len(titles(client.get("/api/plays"))) == 2
    with db.connect() as conn:
        last = conn.execute("SELECT last_entry_at FROM stations WHERE id = 1").fetchone()[0]
    assert last == START  # so the time it was deleted is reported as a gap


def test_a_mount_can_only_be_used_once(client, syncer):
    add(client, "1", "A")
    add(client, "2", "B")
    assert add(client, "3", "A").json()["detail"] == "1 already uses this mount"
    body = {"name": "2", "mount": "A", "active": True, "spotify_lookups": True}
    assert client.put(f"{ADMIN}/2", json=body).status_code == 409
    client.delete(f"{ADMIN}/1")
    assert "restore" in client.put(f"{ADMIN}/2", json=body).json()["detail"]


@pytest.mark.parametrize(
    ("name", "mount"), [("", "A"), ("  ", "A"), ("x" * 61, "A"), ("a", ""), ("a", "../x?y=1")]
)
def test_invalid_stations(client, syncer, name, mount):
    assert add(client, name, mount).status_code == 422
    body = {"name": name, "mount": mount, "active": True, "spotify_lookups": True}
    assert client.put(f"{ADMIN}/1", json=body).status_code == 422
    assert stations(client) == []


def test_unknown_station(client, syncer):
    body = {"name": "a", "mount": "A", "active": True, "spotify_lookups": True}
    assert client.put(f"{ADMIN}/9", json=body).status_code == 404
    assert client.delete(f"{ADMIN}/9").status_code == 404


def test_testing_a_feed(client, syncer):
    syncer.fetch = lambda mount: [
        Entry(number * 1000, mount, f"song {number // 2}") for number in range(16)
    ]
    songs = client.post(f"{ADMIN}/test", json={"mount": "NEW"}).json()["songs"]
    assert [song["title"] for song in songs] == [f"song {number}" for number in (7, 6, 5, 4, 3)]
    assert songs[0] == {"started_at": 14000, "artist": "NEW", "title": "song 7"}
    assert stations(client) == []

    def fail(mount):
        raise FeedError("the feed has no songs for NEW")

    syncer.fetch = fail
    response = client.post(f"{ADMIN}/test", json={"mount": "NEW"})
    assert response.status_code == 422
    assert "no songs for NEW" in response.json()["detail"]
    assert client.post(f"{ADMIN}/test", json={"mount": "a&b"}).status_code == 422


def test_needs_the_login(anonymous):
    assert anonymous.post(ADMIN, json={"name": "a", "mount": "A"}).status_code == 401
    assert anonymous.get("/admin").status_code == 303


def test_page(client):
    assert 'src="static/admin.js"' in client.get("/admin").text
