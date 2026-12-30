from datetime import date, datetime

import pytest

from app import api, stats
from app.feed import Entry
from app.stats import Period, allowed_buckets, bucket_end, bucket_start, default_bucket
from app.sync import save_entries
from tests.helpers import DAY, START, fill

HOUR = 3600 * 1000
D = date.fromisoformat


@pytest.fixture
def today(monkeypatch):
    """Set the app's date. START is 2026-12-30, a Wednesday."""

    def set_today(day):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.combine(D(day), datetime.min.time(), tz)

        monkeypatch.setattr(api, "datetime", Clock)

    return set_today


@pytest.mark.parametrize(
    ("day", "size", "start", "end"),
    [
        ("2027-01-03", "week", "2026-12-28", "2027-01-03"),  # a Sunday, across the year
        ("2027-01-04", "week", "2027-01-04", "2027-01-10"),
        ("2028-02-15", "month", "2028-02-01", "2028-02-29"),
        ("2026-12-31", "month", "2026-12-01", "2026-12-31"),
        ("2026-12-31", "day", "2026-12-31", "2026-12-31"),
    ],
)
def test_bucket_limits(day, size, start, end):
    assert bucket_start(D(day), size) == D(start)
    assert bucket_end(D(start), size) == D(end)


def test_bucket_sizes():
    def period(days):
        return Period(date(2020, 1, 1), date.fromordinal(date(2020, 1, 1).toordinal() + days - 1))

    sizes = [default_bucket(period(days)) for days in (7, 30, 31, 91, 182, 365, 366, 367, 3000)]
    assert sizes == ["day", "day", "day", "week", "week", "week", "week", "month", "month"]
    assert allowed_buckets(period(750)) == ["day", "week", "month"]
    assert allowed_buckets(period(751)) == ["week", "month"]
    assert allowed_buckets(period(40000)) == ["month"]


@pytest.mark.parametrize("station", [None, 1])
@pytest.mark.parametrize("start", [None, D("2026-12-30"), D("2027-01-08")])
def test_counting_only_reads_an_index(db, settings, station, start):
    """Otherwise each play is looked up in the table, which is slow after a year."""
    fill(db, settings, [(1, START + day * DAY, "A", f"day {day}") for day in range(10)])
    with db.connect() as conn:
        sql, values = stats.song_plays(conn, station, start, D("2027-01-08"))
        plan = [row["detail"] for row in conn.execute(f"EXPLAIN QUERY PLAN {sql}", values)]
    assert any(" p USING COVERING INDEX plays_" in step for step in plan)


def test_weeks(client, db, settings, today):
    # Data starts on Wednesday 30 December. The second week is complete, the third is empty.
    plays = [(1, START, "A", "x"), (1, START + 1, "A", "y")]
    plays += [(1, START + 5 * DAY + i, "A", "x" if i % 2 else f"z{i}") for i in range(6)]
    plays += [(1, START + 19 * DAY, "B", "late")]
    fill(db, settings, plays)
    today("2027-01-20")

    result = client.get("/api/stats?from=2026-12-23&to=2027-01-20&bucket=week").json()
    assert result["bucket"] == "week"
    bars = result["buckets"]
    assert [bar["start"] for bar in bars] == [
        "2026-12-21", "2026-12-28", "2027-01-04", "2027-01-11", "2027-01-18",
    ]  # fmt: skip
    assert [bar["plays"] for bar in bars] == [0, 2, 6, 0, 1]
    assert [bar["songs"] for bar in bars] == [0, 2, 4, 0, 1]
    assert [bar["partial"] for bar in bars] == [True, True, False, False, True]
    assert [bar["no_data"] for bar in bars] == [True, False, False, False, False]
    assert bars[2]["top"] == {"artist": "A", "title": "x", "plays": 3}
    assert bars[3]["top"] is None
    details = client.get("/api/stats/details?from=2026-12-23&to=2027-01-20").json()
    assert details["totals"] == {"plays": 9, "songs": 6, "artists": 2}


def test_missing_days(client, db, settings, today):
    fill(db, settings, [(1, START + DAY, "A", "x"), (2, START + 3 * DAY, "A", "x")])
    today("2027-01-05")

    def days(params):
        result = client.get(f"/api/stats?{params}").json()
        return result["from"], result["to"]

    # From the first play of the station until today
    assert days("") == ("2026-12-31", "2027-01-05")
    assert days("station=2") == ("2027-01-02", "2027-01-05")
    assert days("from=2027-01-03&to=2028-01-01") == ("2027-01-03", "2027-01-05")
    assert days("to=2027-01-01") == ("2026-12-31", "2027-01-01")
    first_days = {s["id"]: s["first_day"] for s in client.get("/api/status").json()["stations"]}
    assert (first_days[1], first_days[2]) == ("2026-12-31", "2027-01-02")


def test_previous_period(client, db, settings, today):
    fill(db, settings, [(1, START + day * DAY, "A", str(day)) for day in range(20)])
    today("2027-01-18")
    result = client.get("/api/stats/details?from=2027-01-12&to=2027-01-18").json()
    assert result["previous"] == {
        "from": "2027-01-05", "to": "2027-01-11", "plays": 7, "songs": 7, "artists": 1,
    }  # fmt: skip
    # The earlier period would include the incomplete first day.
    result = client.get("/api/stats/details?from=2027-01-09&to=2027-01-18").json()
    assert result["previous"] is None


def test_only_today(client, db, settings, today):
    """As the shortcut asks for it, while the day is not over yet."""
    today("2027-01-01")
    plays = [(START, "First"), (START + DAY, "Before"), (START + DAY + HOUR, "Yesterday")]
    plays += [(START + 2 * DAY, "Today"), (START + 2 * DAY + HOUR, "Before")]
    fill(db, settings, [(1, moment, "A", title) for moment, title in plays])
    day = "from=2027-01-01&to=2027-01-01"

    details = client.get(f"/api/stats/details?{day}").json()
    assert (details["totals"]["plays"], details["totals"]["songs"]) == (2, 2)
    previous = details["previous"]
    assert (previous["from"], previous["to"]) == ("2026-12-31", "2026-12-31")
    assert previous["plays"] == 2

    songs = client.get(f"/api/stats/songs?{day}").json()["songs"]
    assert {entry["song"]["title"] for entry in songs} == {"Today", "Before"}

    graph = client.get(f"/api/stats?{day}").json()
    assert graph["bucket"] == "day"
    assert [(bar["start"], bar["plays"], bar["partial"]) for bar in graph["buckets"]] == [
        ("2027-01-01", 2, True)
    ]


def test_one_song(client, db, settings, today):
    fill(db, settings, [(1, START, "A", "x"), (1, START + 1, "A", "y"), (1, START + DAY, "A", "x")])
    today("2027-01-01")
    [play] = [
        play for play in client.get("/api/plays").json()["plays"] if play["song"]["title"] == "y"
    ]
    result = client.get(f"/api/stats?song={play['song']['id']}").json()
    assert [bar["plays"] for bar in result["buckets"]] == [1, 0, 0]
    assert "totals" not in result


def test_heatmap_of_one_song(client, db, settings):
    # START is midnight at the start of Wednesday 30 December.
    plays = [
        (1, START + 23 * HOUR, "A", "x"),
        (2, START + 23 * HOUR, "A", "x"),
        (1, START + 23 * HOUR + 1, "A", "other"),
        (1, START + 24 * HOUR, "A", "x"),
        (1, START + 25 * HOUR, "A", "other"),  # or the next one would be the same play
        (1, START + 7 * DAY + 23 * HOUR, "A", "x"),
        (3, START, "A", "x"),
    ]
    fill(db, settings, plays)
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 3")
    songs = client.get("/api/stats/songs").json()["songs"]
    [song_id] = [entry["song"]["id"] for entry in songs if entry["song"]["title"] == "x"]
    heatmap = client.get(f"/api/songs/{song_id}").json()["heatmap"]
    assert (len(heatmap), {len(hours) for hours in heatmap}) == (7, {24})
    assert heatmap[2][23] == 3
    assert heatmap[3][0] == 1
    assert sum(map(sum, heatmap)) == 4


def test_gaps(client, db, settings, today):
    fill(db, settings, [(1, START + day * DAY, "A", str(day)) for day in range(5)])
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO sync_runs (station_id, ran_at, ok, gap_from, gap_to) "
            "VALUES (1, 1, 1, ?, ?)",
            (START + DAY - HOUR, START + DAY + HOUR),
        )
    today("2027-01-03")
    bars = client.get("/api/stats").json()["buckets"]
    assert [bar["gaps"] for bar in bars] == [["Station 1"], ["Station 1"], [], [], []]


def test_top_songs_pages(client, db, settings, today):
    fill(db, settings, [(1, START + i, "A", f"{i % 35}") for i in range(105)])
    today("2027-01-03")
    first = client.get("/api/stats/songs").json()
    second = client.get(f"/api/stats/songs?offset={first['next']}").json()
    assert (len(first["songs"]), len(second["songs"]), second["next"]) == (20, 15, None)
    ids = {entry["song"]["id"] for entry in first["songs"] + second["songs"]}
    assert len(ids) == 35


def test_details(client, db, settings, today):
    plays = [
        (1, START + 23 * HOUR, "INNA & SEAN PAUL", "x"),
        (1, START + 24 * HOUR, "INNA FT. SOMEONE", "y"),
        (1, START + 25 * HOUR, "ИННА", "z"),
        (1, START + 31 * DAY, "New", "song"),
    ]
    fill(db, settings, plays)
    today("2027-01-07")
    details = client.get("/api/stats/details").json()
    assert details["new_songs"] == {"available_from": "2027-01-29", "count": None, "songs": []}
    assert {(a["artist"], a["plays"]) for a in details["artists"]} == {
        ("INNA & SEAN PAUL", 1),
        ("ИННА", 2),
    }

    today("2027-02-01")
    new = client.get("/api/stats/details").json()["new_songs"]
    assert new["count"] == 1
    assert new["songs"][0]["song"]["title"] == "song"
    assert client.get("/api/stats/details?station=1").json()["new_songs"] == new


def test_artist_spellings_count_together(client, db, settings, today):
    plays = [(1, START, "ROBI", "x"), (1, START + 1, "Роби", "y"), (1, START + 2, "Z", "z")]
    fill(db, settings, plays)
    today("2026-12-31")
    artists = client.get("/api/stats/details").json()["artists"]
    assert artists[0] == {"artist": "Роби", "plays": 2, "songs": 2}


def music(client, params=""):
    entries = client.get(f"/api/stats/music?{params}").json()["music"]
    return {entry["station"]: (entry["music_s"], entry["total_s"]) for entry in entries}


def add_station(db, settings, station, plays, *, synced):
    """plays: (seconds after START, seconds long)"""
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO stations (id, mount, name, sort_order) VALUES (?, ?, 'x', 0)",
            (station, f"M{station}"),
        )
        entries = [Entry(START + at * 1000, "A", f"{at}", duration=length) for at, length in plays]
        save_entries(conn, station, entries, settings.timezone, START + 100 * DAY)
        conn.execute(
            "INSERT INTO sync_runs (station_id, ran_at, ok) VALUES (?, ?, 1)",
            (station, START + synced * 1000),
        )


def test_music_time(client, db, settings, today):
    today("2026-12-31")
    # The second song starts before the first one ends. The last one has not ended yet.
    add_station(db, settings, 1, [(1000, 200), (1100, 300), (1950, 200)], synced=2000)
    # An unknown length does not count as music.
    add_station(db, settings, 2, [(0, None), (500, 100)], synced=1000)
    assert music(client) == {1: (100 + 300 + 50, 1000), 2: (100, 1000)}
    # Every station is shown, also if the rest of the page is about one of them.
    assert music(client, "from=2026-12-31") == {1: (0, 0), 2: (0, 0)}


def test_music_time_across_midnight(client, db, settings, today):
    today("2026-12-31")
    add_station(db, settings, 1, [(-1000, 200), (-100, 300), (600, 400)], synced=1000)
    assert music(client, "to=2026-12-29") == {1: (300, 1000)}
    assert music(client, "from=2026-12-30") == {1: (200 + 400, 1000)}
    assert music(client) == {1: (900, 2000)}


def test_music_time_without_gaps(client, db, settings, today):
    today("2026-12-31")
    add_station(db, settings, 1, [(0, 200), (5000, 200)], synced=5400)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO sync_runs (station_id, ran_at, ok, gap_from, gap_to) "
            "VALUES (1, 1, 1, ?, ?)",
            (START, START + 5000 * 1000),
        )
    # The song before the gap is known, and so is the time it took.
    assert music(client) == {1: (400, 600)}


def test_no_data(client):
    result = client.get("/api/stats/details").json()
    assert result["totals"] == {"plays": 0, "songs": 0, "artists": 0}
    assert result["previous"] is None
    assert result["artists"] == []
    assert len(client.get("/api/stats").json()["buckets"]) == 1
    assert client.get("/api/stats/songs").json() == {"songs": [], "next": None}


@pytest.mark.parametrize(
    "bad",
    ["from=2026-12-02&to=2026-12-01", "from=3000-01-01", "from=0001-01-01", "bucket=x"],
)
def test_bad_parameters(client, bad):
    response = client.get(f"/api/stats?{bad}")
    assert response.status_code == 422
