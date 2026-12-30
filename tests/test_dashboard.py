from datetime import date

import pytest

from app import stats
from tests.helpers import DAY, START, fill


def test_dashboard(client, db, settings):
    fill(db, settings, [(1, START + i, "A", f"song {i % 12}") for i in range(40)])
    data = client.get("/api/dashboard?station=1").json()
    assert len(data["recent"]) == 16
    assert data["recent"][0]["song"]["title"] == "song 3"
    assert len(data["top"]["lifetime"]) == 10
    # Songs 0 to 3 were played four times. The most recent one comes first.
    assert [entry["plays"] for entry in data["top"]["lifetime"]] == [4] * 4 + [3] * 6
    assert data["top"]["lifetime"][0]["song"]["title"] == "song 3"
    assert client.get("/api/dashboard?station=9").status_code == 404


def test_dashboard_of_all_stations(client, db, settings):
    fill(db, settings, [(1, START, "A", "x"), (2, START + 1, "A", "x"), (3, START + 2, "A", "x")])
    with db.connect() as conn:
        conn.execute("UPDATE stations SET active = 0 WHERE id = 2")
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 3")
    data = client.get("/api/dashboard").json()
    # Paused stations count, deleted ones do not.
    assert [play["station_id"] for play in data["recent"]] == [2, 1]
    assert [entry["plays"] for entry in data["top"]["lifetime"]] == [2]


def test_station_page_links_to_the_home_page(client):
    assert '<base href="../" />' in client.get("/station/1").text
    assert '<base href="./" />' in client.get("/").text
    assert client.get("/station/x").status_code == 404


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


@pytest.mark.parametrize("station", [None, 1, 2])
def test_top_lists_at_once(db, settings, station):
    """The lists of the home page are the same as when each is made by itself."""
    plays = [(1 + n % 2, START + n * DAY + n, "A", f"song {n % 7 * n % 5}") for n in range(40)]
    fill(db, settings, plays)
    starts = [date(2027, 2, 1), date(2027, 1, 1), date.min]
    with db.connect() as conn:
        lists = stats.top_songs_since(conn, station, starts, limit=3)
        assert lists == [stats.top_songs(conn, station, start, limit=3) for start in starts]
    assert all(lists)
