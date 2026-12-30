from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app import main, usage
from app.clock import DAY, HOUR
from app.db import MIGRATIONS, Database
from app.deezer import DeezerClient
from app.usage import DEEZER, RADIO, SLOT, SPOTIFY, count_request, history

SOFIA = ZoneInfo("Europe/Sofia")


def moment(*parts):
    return int(datetime(*parts, tzinfo=SOFIA).timestamp() * 1000)


def rows(db):
    with db.connect() as conn:
        return [tuple(row) for row in conn.execute("SELECT * FROM external_requests")]


def add(db, *values):
    with db.connect() as conn:
        conn.executemany("INSERT INTO external_requests VALUES (?, ?, ?)", values)


def totals(period, service):
    return [bar["requests"][service] for bar in period["bars"]]


def test_one_row_per_half_hour_and_service(db, monkeypatch):
    now = moment(2026, 12, 29, 10, 29, 59) / 1000
    monkeypatch.setattr(usage, "now_ms", lambda: int(now * 1000))
    for service in (SPOTIFY, SPOTIFY, RADIO):
        count_request(db, service)
    now += 1
    count_request(db, SPOTIFY)
    ten = moment(2026, 12, 29, 10)
    assert rows(db) == [(ten, RADIO, 1), (ten, SPOTIFY, 2), (ten + SLOT, SPOTIFY, 1)]


def test_counting_never_stops_a_request(db):
    with db.connect() as conn:
        conn.execute("DROP TABLE external_requests")
    count_request(db, SPOTIFY)


def test_deezer_and_feeds_are_counted(client, db, monkeypatch):
    http = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})))
    DeezerClient(http, db).search("x")
    monkeypatch.setattr(main, "fetch", lambda mount: [])
    client.app.state.syncer.fetch("A")
    assert [row[1:] for row in rows(db)] == [(DEEZER, 1), (RADIO, 1)]


def test_history(db):
    now = moment(2026, 12, 29, 14, 40)
    slot = moment(2026, 12, 29, 14, 30)
    add(
        db,
        (slot, SPOTIFY, 1),
        (slot, RADIO, 5),  # saved, but not shown
        (slot - DAY + SLOT, SPOTIFY, 2),  # the first bar of the day
        (slot - DAY, SPOTIFY, 4),  # only in the week
        (moment(2026, 12, 23, 0), DEEZER, 8),
        (moment(2026, 12, 22, 17, 30), SPOTIFY, 16),  # too old
    )
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO spotify_blocks (client_id, started_at, ends_at) VALUES (?, ?, 1)",
            [("a", now), ("a", now - 3 * DAY), ("a", now - 8 * DAY)],
        )
        found = history(conn, now, SOFIA)
    assert found["services"] == (SPOTIFY, DEEZER)
    day, week = found["day"], found["week"]
    assert day["bars"][-1]["requests"] == {SPOTIFY: 1, DEEZER: 0}
    assert len(day["bars"]) == 48
    assert totals(day, SPOTIFY)[0] == 2
    assert totals(day, SPOTIFY)[-1] == 1
    assert sum(totals(day, SPOTIFY)) == 3
    assert len(week["bars"]) == 28
    assert week["bars"][-1]["start"] == moment(2026, 12, 29, 12)
    assert week["bars"][0]["start"] == moment(2026, 12, 22, 18)
    assert totals(week, SPOTIFY)[-5:] == [6, 0, 0, 0, 1]
    assert totals(week, DEEZER)[1] == 8
    assert week["blocks"] == 2
    assert 6.8 < week["days"] < 7


def test_the_average_only_covers_days_with_counts(db):
    now = moment(2026, 12, 29, 12)
    with db.connect() as conn:
        assert history(conn, now, SOFIA)["week"]["days"] == 1
        add(db, (now - 2 * DAY, SPOTIFY, 1))
        assert history(conn, now, SOFIA)["week"]["days"] == 2


def test_bars_start_at_local_midnight_when_the_clock_changes(db):
    now = moment(2026, 10, 26, 13)  # the clock went back on the 25th
    with db.connect() as conn:
        starts = [bar["start"] for bar in history(conn, now, SOFIA)["week"]["bars"]]
    assert moment(2026, 10, 25, 0) in starts
    assert moment(2026, 10, 24, 0) in starts
    assert max(b - a for a, b in zip(starts, starts[1:], strict=False)) == 7 * HOUR


def test_the_old_counts_are_kept(tmp_path):
    before = tmp_path / "before"
    before.mkdir()
    for file in sorted(MIGRATIONS.glob("*.sql"))[:2]:
        (before / file.name).write_text(file.read_text(encoding="utf-8"), encoding="utf-8")
    db = Database(tmp_path / "data")
    db.migrate(before)
    with db.connect() as conn:
        conn.execute("INSERT INTO spotify_usage VALUES (3600000, 5)")
    db.migrate()
    assert rows(db) == [(3600000, SPOTIFY, 5)]
