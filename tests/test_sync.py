from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app import sync
from app.db import Database
from app.feed import Entry, FeedError, parse
from app.sync import HOUR, Syncer, now_ms, save_entries, seed_stations
from tests.conftest import FIXTURES

SOFIA = ZoneInfo("Europe/Sofia")
NOW = 2_000_000_000_000
FEEDS = {file.stem: parse(file.read_bytes()) for file in (FIXTURES / "feeds").glob("*.xml")}


def add_station(db, mount="M"):
    with db.connect() as conn:
        return conn.execute(
            "INSERT INTO stations (mount, name, sort_order) VALUES (?, ?, 1)", (mount, mount)
        ).lastrowid


def save(db, station, entries, now=NOW):
    with db.transaction() as conn:
        return save_entries(conn, station, entries, SOFIA, now)


def plays(db, station=1):
    with db.connect() as conn:
        return [
            tuple(row)
            for row in conn.execute(
                """SELECT p.started_at, n.artist_raw, n.title_raw FROM plays p
                JOIN radio_names n ON n.id = p.radio_name_id
                WHERE station_id = ? ORDER BY started_at""",
                (station,),
            )
        ]


def test_repeated_entries_are_one_play(db):
    station = add_station(db)
    entries = [
        Entry(1000, "AC / DC", "TOUCH TOO MUCH"),
        Entry(2000, "AC / DC", "TOUCH TOO MUCH"),
        Entry(3000, "LINKIN PARK", "NUMB"),
        Entry(4000, "LINKIN PARK", "NUMB"),
        Entry(5000, "AC/DC", "Touch Too Much"),
    ]
    assert save(db, station, entries) == (3, None)
    assert [play[0] for play in plays(db)] == [1000, 3000, 5000]


def test_same_song_after_a_long_time_is_still_one_play(db):
    station = add_station(db)
    save(db, station, [Entry(1000, "A", "B")])
    assert save(db, station, [Entry(1000 + 9 * HOUR, "A", "B")])[0] == 0
    assert len(plays(db)) == 1


@pytest.mark.parametrize("mount", sorted(FEEDS))
def test_real_feeds_give_the_same_plays_however_they_are_split(settings, tmp_path, mount):
    entries = FEEDS[mount]
    results = []
    for split in (0, 1, 7, 20, 33, 49, 50):
        db = Database(tmp_path / str(split))
        db.migrate()
        station = add_station(db)
        save(db, station, entries[:split])
        assert save(db, station, entries)[1] is None
        assert save(db, station, entries) == (0, None)  # nothing new the second time
        results.append(plays(db))
    assert all(result == results[0] for result in results)
    assert len(results[0]) == {"RADIO_CITYAAC_L": 26, "RADIO_ENERGYAAC_L": 26}.get(mount, 25)


def test_missing_and_changed_radio_ids(db):
    station = add_station(db)
    entries = [
        Entry(1000, "QUEEN", "INNUENDO", radio_id="D1"),
        Entry(2000, "QUEEN", "INNUENDO", radio_id=None),
        Entry(3000, "QUEEN", "INNUENDO", radio_id="D2"),
    ]
    assert save(db, station, entries)[0] == 1
    with db.connect() as conn:
        ids = conn.execute("SELECT radio_id FROM station_song_ids ORDER BY radio_id").fetchall()
    assert [row[0] for row in ids] == ["D1", "D2"]


def test_known_radio_id_with_a_corrected_spelling_is_the_same_song(db):
    station = add_station(db)
    save(db, station, [Entry(1000, "GREEN DAY", "WAKE UP WHEN SEPTEMBER ENDS", radio_id="D1")])
    fixed = Entry(2000, "GREEN DAY", "WAKE ME UP WHEN SEPTEMBER ENDS", radio_id="D1")
    assert save(db, station, [fixed])[0] == 0


def test_reused_radio_id_is_another_song(db):
    station = add_station(db)
    save(db, station, [Entry(1000, "QUEEN", "INNUENDO", radio_id="D1")])
    save(db, station, [Entry(2000, "QUEEN", "RADIO GA GA", radio_id="D1")])
    save(db, station, [Entry(3000, "NIRVANA", "IN BLOOM", radio_id="D1")])
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM songs").fetchone()[0] == 3


def test_same_radio_id_on_another_station_is_unrelated(db):
    first, second = add_station(db, "A"), add_station(db, "B")
    save(db, first, [Entry(1000, "GREEN DAY", "WAKE UP WHEN SEPTEMBER ENDS", radio_id="D1")])
    save(db, second, [Entry(1000, "GREEN DAY", "WAKE ME UP WHEN SEPTEMBER ENDS", radio_id="D1")])
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM songs").fetchone()[0] == 2


def test_gap(db):
    station = add_station(db)
    assert save(db, station, [Entry(1000, "A", "B")])[1] is None
    assert save(db, station, [Entry(1000, "A", "B"), Entry(2000, "C", "D")])[1] is None
    assert save(db, station, [Entry(5000, "E", "F")])[1] == (2000, 5000)


def test_future_entries_do_not_block_later_ones(db):
    station = add_station(db)
    save(db, station, [Entry(NOW + 5 * HOUR, "A", "B"), Entry(NOW - 1000, "C", "D")])
    assert save(db, station, [Entry(NOW, "E", "F")])[0] == 1
    assert [play[1] for play in plays(db)] == ["C", "E"]


@pytest.mark.parametrize(
    ("utc", "date", "hour"),
    [
        (datetime(2026, 12, 29, 21, 59, tzinfo=UTC), "2026-12-29", 23),
        (datetime(2026, 12, 29, 22, 0, tzinfo=UTC), "2026-12-30", 0),
        (datetime(2026, 7, 1, 20, 59, tzinfo=UTC), "2026-07-01", 23),
        (datetime(2026, 7, 1, 21, 0, tzinfo=UTC), "2026-07-02", 0),
        # Clocks go back at 04:00 on 25 October, so 03:30 happens twice.
        (datetime(2026, 10, 25, 0, 30, tzinfo=UTC), "2026-10-25", 3),
        (datetime(2026, 10, 25, 1, 30, tzinfo=UTC), "2026-10-25", 3),
        # Clocks go forward at 03:00 on 29 March.
        (datetime(2026, 3, 29, 1, 0, tzinfo=UTC), "2026-03-29", 4),
    ],
)
def test_local_date(db, utc, date, hour):
    station = add_station(db)
    save(db, station, [Entry(int(utc.timestamp() * 1000), "A", "B")])
    with db.connect() as conn:
        assert tuple(conn.execute("SELECT local_date, local_hour FROM plays").fetchone()) == (
            date,
            hour,
        )


def test_stations_are_only_seeded_once(db):
    seed_stations(db, (("Радио 1", "A", False), ("B", "B", True)))
    with db.connect() as conn:
        conn.execute("DELETE FROM stations WHERE mount = 'B'")
        conn.execute("UPDATE stations SET deleted_at = 1")
    seed_stations(db, (("Other", "C", True),))
    with db.connect() as conn:
        rows = conn.execute("SELECT name, mount, spotify_lookups FROM stations").fetchall()
    assert [tuple(row) for row in rows] == [("Радио 1", "A", 0)]


def test_one_failing_station_does_not_stop_the_others(settings, db):
    mounts = ("BROKEN", "CRASH", "GOOD", "PAUSED")
    seed_stations(db, tuple((str(n), mount, True) for n, mount in enumerate(mounts, 1)))
    with db.connect() as conn:
        conn.execute("UPDATE stations SET active = 0 WHERE mount = 'PAUSED'")
    called = []

    def fetch(mount):
        called.append(mount)
        if mount == "BROKEN":
            raise FeedError("the feed answered with error 500")
        if mount == "CRASH":
            raise ZeroDivisionError("oops")
        return [Entry(1000, "A", "B")]

    announced = []
    Syncer(settings, db, fetch, lambda: announced.append(1)).sync_all()
    assert called == ["BROKEN", "CRASH", "GOOD"]
    assert announced == [1]
    with db.connect() as conn:
        runs = conn.execute("SELECT ok, new_plays, error FROM sync_runs ORDER BY id").fetchall()
    assert [tuple(run) for run in runs] == [
        (0, 0, "the feed answered with error 500"),
        (0, 0, "unexpected error: oops"),
        (1, 1, None),
    ]


def test_health(settings, db, monkeypatch):
    syncer = Syncer(settings, db, lambda mount: [Entry(1000, "A", "B")])
    start = now_ms()
    monkeypatch.setattr(sync, "now_ms", lambda: start + 3 * HOUR)
    assert syncer.is_healthy()  # there is nothing to sync
    seed_stations(db, (("1", "A", True),))
    assert not syncer.is_healthy()
    syncer.sync_all()
    assert syncer.is_healthy()
    monkeypatch.setattr(sync, "now_ms", lambda: start + 6 * HOUR)
    assert not syncer.is_healthy()
    syncer.settings = replace(settings, sync_interval_minutes=240)
    assert syncer.is_healthy()


def test_thread_syncs_on_start_and_on_request(settings, db):
    import threading

    seed_stations(db, (("1", "A", True),))
    synced = threading.Semaphore(0)

    def fetch(mount):
        synced.release()
        return [Entry(1000, "A", "B")]

    syncer = Syncer(settings, db, fetch)
    syncer.start()
    assert synced.acquire(timeout=5)
    syncer.sync_soon()
    assert synced.acquire(timeout=5)
    syncer.stop()
    assert not syncer._thread.is_alive()
    assert list(db.backup_dir.glob("daily-*.db"))


def test_old_runs_are_removed_but_gaps_stay(settings, db):
    station = add_station(db)
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO sync_runs (station_id, ran_at, ok, gap_from) VALUES (?, ?, 1, ?)",
            [(station, 1, None), (station, 1, 5), (station, now_ms(), None)],
        )
    Syncer(settings, db)._maintain()
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM sync_runs").fetchone()[0] == 2


def test_an_entry_in_the_future_waits_for_the_next_sync(db):
    minute = 60_000
    station = add_station(db)
    early = Entry(NOW + 9 * minute, "A", "early")
    normal = [Entry(NOW + minute, "B", "b"), Entry(NOW + 4 * minute, "C", "c")]
    assert save(db, station, [Entry(NOW, "Z", "z"), early]) == (1, None)
    assert save(db, station, [Entry(NOW, "Z", "z"), *normal, early], NOW + 5 * minute)[0] == 2
    assert save(db, station, [Entry(NOW, "Z", "z"), *normal, early], NOW + 9 * minute)[0] == 1
    assert [play[1] for play in plays(db)] == ["Z", "B", "C", "A"]
