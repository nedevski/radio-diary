from datetime import date, datetime

import pytest

from app import api, stats
from app.stats import Period, allowed_buckets, bucket_end, bucket_start, default_bucket
from tests.test_plays import DAY, START, fill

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


def test_sql_and_python_agree_on_buckets(db):
    with db.connect() as conn:
        for offset in range(800):
            day = date.fromordinal(D("2026-01-01").toordinal() + offset)
            for size, sql in stats.BUCKET_SQL.items():
                found = conn.execute(
                    f"SELECT {sql} FROM (SELECT ? AS local_date) p", (day.isoformat(),)
                ).fetchone()[0]
                assert found == bucket_start(day, size).isoformat()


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
    assert result["totals"] == {"plays": 9, "songs": 6, "artists": 2}


def test_named_ranges(client, db, settings, today):
    fill(db, settings, [(1, START + day * DAY, "A", str(day)) for day in range(101)])
    today("2027-04-09")
    lengths = {}
    for name in ("week", "month", "3months", "6months", "year", "lifetime"):
        result = client.get(f"/api/stats?range={name}").json()
        assert result["to"] == "2027-04-09"
        lengths[name] = (D(result["to"]) - D(result["from"])).days + 1
    assert lengths == {
        "week": 7, "month": 30, "3months": 91, "6months": 182, "year": 365, "lifetime": 101,
    }  # fmt: skip
    assert client.get("/api/stats").json()["from"] == "2027-03-11"  # a month


def test_previous_period(client, db, settings, today):
    fill(db, settings, [(1, START + day * DAY, "A", str(day)) for day in range(20)])
    today("2027-01-18")
    result = client.get("/api/stats?range=week").json()
    assert result["previous"] == {
        "from": "2027-01-05", "to": "2027-01-11", "plays": 7, "songs": 7, "artists": 1,
    }  # fmt: skip
    # The earlier period would include the incomplete first day.
    result = client.get("/api/stats?from=2027-01-09&to=2027-01-18").json()
    assert result["previous"] is None


def test_one_song(client, db, settings, today):
    fill(db, settings, [(1, START, "A", "x"), (1, START + 1, "A", "y"), (1, START + DAY, "A", "x")])
    today("2027-01-01")
    [play] = [
        play for play in client.get("/api/plays").json()["plays"] if play["song"]["title"] == "y"
    ]
    result = client.get(f"/api/stats?range=lifetime&song={play['song']['id']}").json()
    assert [bar["plays"] for bar in result["buckets"]] == [1, 0, 0]
    assert "totals" not in result


def test_gaps(client, db, settings, today):
    fill(db, settings, [(1, START + day * DAY, "A", str(day)) for day in range(5)])
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO sync_runs (station_id, ran_at, ok, gap_from, gap_to) "
            "VALUES (1, 1, 1, ?, ?)",
            (START + DAY - HOUR, START + DAY + HOUR),
        )
    today("2027-01-03")
    bars = client.get("/api/stats?range=lifetime").json()["buckets"]
    assert [bar["gaps"] for bar in bars] == [["Station 1"], ["Station 1"], [], [], []]


def test_top_songs_pages(client, db, settings, today):
    fill(db, settings, [(1, START + i, "A", f"{i % 35}") for i in range(105)])
    today("2027-01-03")
    first = client.get("/api/stats/songs?range=lifetime").json()
    second = client.get(f"/api/stats/songs?range=lifetime&offset={first['next']}").json()
    assert (len(first["songs"]), len(second["songs"]), second["next"]) == (30, 5, None)
    ids = {entry["song"]["id"] for entry in first["songs"] + second["songs"]}
    assert len(ids) == 35


def test_details(client, db, settings, today):
    # Wednesday 30 December: 23:00 and Thursday 31 December: 00:00
    plays = [
        (1, START + 23 * HOUR, "INNA & SEAN PAUL", "x"),
        (1, START + 24 * HOUR, "INNA FT. SOMEONE", "y"),
        (1, START + 25 * HOUR, "ИННА", "z"),
        (1, START + 31 * DAY, "New", "song"),
    ]
    fill(db, settings, plays)
    today("2027-01-07")
    details = client.get("/api/stats/details?range=lifetime").json()
    assert details["heatmap"]["plays"][2][23] == 1
    assert details["heatmap"]["plays"][3][0] == 1
    assert details["heatmap"]["days"] == [1, 1, 2, 2, 1, 1, 1]
    assert details["new_songs"] == {"available_from": "2027-01-29", "count": None, "songs": []}
    assert {(a["artist"], a["plays"]) for a in details["artists"]} == {
        ("INNA & SEAN PAUL", 1),
        ("ИННА", 2),
    }

    today("2027-02-01")
    new = client.get("/api/stats/details?range=lifetime").json()["new_songs"]
    assert new["count"] == 1
    assert new["songs"][0]["song"]["title"] == "song"
    assert client.get("/api/stats/details?range=lifetime&station=1").json()["new_songs"] == new


def test_artist_spellings_count_together(client, db, settings, today):
    plays = [(1, START, "ROBI", "x"), (1, START + 1, "Роби", "y"), (1, START + 2, "Z", "z")]
    fill(db, settings, plays)
    today("2026-12-31")
    artists = client.get("/api/stats/details?range=lifetime").json()["artists"]
    assert artists[0] == {"artist": "Роби", "plays": 2, "songs": 2}


def test_no_data(client):
    result = client.get("/api/stats?range=lifetime").json()
    assert result["totals"] == {"plays": 0, "songs": 0, "artists": 0}
    assert result["previous"] is None
    assert len(result["buckets"]) == 1
    details = client.get("/api/stats/details").json()
    assert details["artists"] == [] and details["heatmap"]["days"] == [0] * 7
    assert client.get("/api/stats/songs").json() == {"songs": [], "next": None}


@pytest.mark.parametrize(
    "bad",
    ["from=2026-12-02&to=2026-12-01", "from=3000-01-01", "from=0001-01-01", "range=x", "bucket=x"],
)
def test_bad_parameters(client, bad):
    response = client.get(f"/api/stats?{bad}")
    assert response.status_code == 422
