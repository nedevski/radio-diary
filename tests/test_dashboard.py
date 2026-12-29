from datetime import date

from app import stats
from tests.test_plays import DAY, START, fill


def test_dashboard(client, db, settings):
    fill(db, settings, [(1, START + i, "A", f"song {i % 12}") for i in range(40)])
    data = client.get("/api/dashboard?station=1").json()
    assert len(data["recent"]) == 10
    assert data["recent"][0]["song"]["title"] == "song 3"
    assert len(data["top"]["lifetime"]) == 10
    # Songs 0 to 3 were played four times. The most recent one comes first.
    assert [entry["plays"] for entry in data["top"]["lifetime"]] == [4] * 4 + [3] * 6
    assert data["top"]["lifetime"][0]["song"]["title"] == "song 3"
    assert client.get("/api/dashboard?station=9").status_code == 404
    assert client.get("/api/dashboard").status_code == 422


def test_periods_and_stations(client, db, settings):
    plays = [(1, START + day * DAY, "A", f"day {day}") for day in range(5)]
    fill(db, settings, [*plays, (2, START, "A", "day 0")])

    def titles(*args):
        with db.connect() as conn:
            return {
                (entry["song"]["title"], entry["plays"]) for entry in stats.top_songs(conn, *args)
            }

    assert titles(1, date(2026, 12, 31), date(2027, 1, 1)) == {("day 1", 1), ("day 2", 1)}
    assert titles(1, date(2027, 1, 1)) == {("day 2", 1), ("day 3", 1), ("day 4", 1)}
    assert ("day 0", 2) in titles(None)
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 2")
    assert ("day 0", 1) in titles(None)
