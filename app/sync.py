"""Collecting plays from the feeds."""

import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from app.db import Database
from app.feed import Entry, FeedError, fetch
from app.names import resolve

log = logging.getLogger(__name__)

HOUR = 3600 * 1000
KEEP_RUNS = 30 * 24 * HOUR


def now_ms() -> int:
    return int(time.time() * 1000)


def seed_stations(db: Database, stations: tuple[tuple[str, str], ...]) -> None:
    """Fill the station list on first start. Deleted stations also count as existing."""
    with db.transaction() as conn:
        if conn.execute("SELECT 1 FROM stations LIMIT 1").fetchone():
            return
        conn.executemany(
            "INSERT INTO stations (name, mount, sort_order) VALUES (?, ?, ?)",
            [(name, mount, order) for order, (name, mount) in enumerate(stations, 1)],
        )


def save_entries(
    conn: sqlite3.Connection, station_id: int, entries: list[Entry], timezone: ZoneInfo, now: int
) -> tuple[int, tuple[int, int] | None]:
    """Save the new plays. Returns their number and the gap before them, if there is one.

    The feed repeats entries: the same play appears again with a newer time. So a song that is
    the same as the station's latest play is never a new play.

    Entries dated in the future wait for the next sync. Saving them would skip the ones before.
    """
    entries = sorted(
        (entry for entry in entries if entry.started_at <= now),
        key=lambda entry: entry.started_at,
    )
    last_entry_at = conn.execute(
        "SELECT last_entry_at FROM stations WHERE id = ?", (station_id,)
    ).fetchone()[0]
    gap = None
    if entries and last_entry_at is not None and entries[0].started_at > last_entry_at:
        gap = (last_entry_at, entries[0].started_at)

    latest = conn.execute(
        """SELECT n.song_id FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
        WHERE p.station_id = ? ORDER BY p.started_at DESC LIMIT 1""",
        (station_id,),
    ).fetchone()
    latest_song = latest["song_id"] if latest else None

    new_plays = 0
    for entry in entries:
        if last_entry_at is not None and entry.started_at <= last_entry_at:
            continue
        last_entry_at = entry.started_at
        name = resolve(conn, station_id, entry, now)
        if name["song_id"] == latest_song:
            continue
        latest_song = name["song_id"]
        local = datetime.fromtimestamp(entry.started_at / 1000, timezone)
        conn.execute(
            """INSERT INTO plays (station_id, radio_name_id, radio_id, started_at, local_date,
            local_hour, duration_s) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                station_id,
                name["id"],
                entry.radio_id,
                entry.started_at,
                local.date().isoformat(),
                local.hour,
                entry.duration,
            ),
        )
        new_plays += 1
    conn.execute("UPDATE stations SET last_entry_at = ? WHERE id = ?", (last_entry_at, station_id))
    return new_plays, gap


class Syncer:
    """Syncs all stations on startup and then at a fixed interval, in one thread."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        fetch: Callable[[str], list[Entry]] = fetch,
        on_new_plays: Callable[[], None] = lambda: None,
    ):
        self.settings = settings
        self.db = db
        self.fetch = fetch
        self.on_new_plays = on_new_plays
        self.started_at = now_ms()
        self._wake = threading.Event()
        self._stopping = False
        self._thread = threading.Thread(target=self._run, name="sync", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        self._thread.join(timeout=5)

    def sync_soon(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while not self._stopping:
            self._wake.clear()
            try:
                self.sync_all()
                self._maintain()
            except Exception:
                log.exception("Sync failed")
            if self._stopping:
                return
            self._wake.wait(self.settings.sync_interval_minutes * 60)

    def sync_all(self) -> None:
        with self.db.connect() as conn:
            stations = conn.execute(
                "SELECT id, name, mount FROM stations WHERE active AND deleted_at IS NULL "
                "ORDER BY sort_order, id"
            ).fetchall()
        for station in stations:
            if self._stopping:
                return
            self.sync_station(station)

    def sync_station(self, station: sqlite3.Row) -> None:
        new_plays, gap, message = 0, None, None
        try:
            entries = self.fetch(station["mount"])
            with self.db.transaction() as conn:
                now = now_ms()
                new_plays, gap = save_entries(
                    conn, station["id"], entries, self.settings.timezone, now
                )
                self._save_run(conn, station["id"], now, new_plays, gap, None)
        except Exception as error:
            # One failing station must not stop the others.
            message = str(error) if isinstance(error, FeedError) else f"unexpected error: {error}"
            log.error("%s: %s", station["name"], message, exc_info=not isinstance(error, FeedError))
            with self.db.transaction() as conn:
                self._save_run(conn, station["id"], now_ms(), 0, None, message)
            return
        log.info("%s: %s new plays", station["name"], new_plays)
        if gap:
            minutes = round((gap[1] - gap[0]) / 60000)
            log.warning("%s: songs may be missing for %s minutes", station["name"], minutes)
        if new_plays:
            self.on_new_plays()

    @staticmethod
    def _save_run(conn, station_id, now, new_plays, gap, error) -> None:
        gap_from, gap_to = gap or (None, None)
        conn.execute(
            """INSERT INTO sync_runs (station_id, ran_at, ok, new_plays, gap_from, gap_to, error)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (station_id, now, error is None, new_plays, gap_from, gap_to, error),
        )

    def _maintain(self) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "DELETE FROM sync_runs WHERE ran_at < ? AND gap_from IS NULL",
                (now_ms() - KEEP_RUNS,),
            )
            conn.execute(
                "DELETE FROM external_requests WHERE started_at < ?", (now_ms() - KEEP_RUNS,)
            )
        self.db.daily_backup(datetime.now(self.settings.timezone).date().isoformat())

    def is_healthy(self) -> bool:
        """False after two hours without a successful sync, or two missed runs if that is longer."""
        limit = max(2 * HOUR, 2 * self.settings.sync_interval_minutes * 60 * 1000)
        with self.db.connect() as conn:
            stations, last_ok = conn.execute(
                """SELECT count(DISTINCT s.id), max(r.ran_at) FROM stations s
                LEFT JOIN sync_runs r ON r.station_id = s.id AND r.ok
                WHERE s.active AND s.deleted_at IS NULL"""
            ).fetchone()
        return not stations or max(last_ok or 0, self.started_at) > now_ms() - limit
