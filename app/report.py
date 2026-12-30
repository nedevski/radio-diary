"""What the tabs Stats and System of the admin page show, from song counts to the log."""

import logging
import platform
import sqlite3
from collections import deque

from app import queries, usage
from app.clock import now_ms
from app.db import Database
from app.matcher import Matcher
from app.sync import Syncer

LOG_LINES = 200
ROWS = 50


class RecentLog(logging.Handler):
    """Keeps the latest log lines in memory, so they are gone after a restart."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self._lines: deque[dict] = deque(maxlen=LOG_LINES)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line = {
                "time": int(record.created * 1000),
                "level": record.levelname,
                "text": self.format(record),  # with the details of an error
            }
        except Exception:
            self.handleError(record)
        else:
            self._lines.append(line)

    def start(self) -> None:
        for logger in self._loggers():
            logger.addHandler(self)

    def stop(self) -> None:
        for logger in self._loggers():
            logger.removeHandler(self)

    @staticmethod
    def _loggers() -> tuple[logging.Logger, ...]:
        main, server = logging.getLogger(), logging.getLogger("uvicorn")
        # The web server usually does not pass its messages on to the main logger.
        return (main,) if server.propagate else (main, server)

    def latest(self) -> list[dict]:
        return list(self._lines)[::-1]


def report(db: Database, matcher: Matcher, syncer: Syncer, recent: RecentLog) -> dict:
    with db.connect() as conn:
        return {
            "songs": queries.song_counts(conn),
            "spotify": {
                "configured": matcher.spotify.configured,
                "error": matcher.error,
                "blocked_until": matcher.spotify.blocked_until,
                "pending": matcher.pending_on_spotify(conn),
                "requests": {
                    service: usage.requests_last_day(conn, service) for service in usage.SHOWN
                },
                "blocks": _rows(
                    conn,
                    """SELECT started_at, ends_at, reason, requests FROM spotify_blocks
                    ORDER BY id DESC LIMIT ?""",
                ),
            },
            "requests": usage.history(conn, now_ms(), syncer.settings.timezone),
            "syncs": _rows(
                conn,
                """SELECT st.name AS station, r.ran_at, r.error, r.gap_from, r.gap_to
                FROM sync_runs r JOIN stations st ON st.id = r.station_id
                WHERE NOT r.ok OR r.gap_from IS NOT NULL ORDER BY r.id DESC LIMIT ?""",
            ),
            "system": {
                "started_at": syncer.started_at,
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "schema": conn.execute("PRAGMA user_version").fetchone()[0],
                "database_bytes": db.path.stat().st_size,
                "backups": [
                    {"name": file.name, "bytes": file.stat().st_size}
                    for file in sorted(db.backup_dir.glob("*.db"), reverse=True)
                ],
            },
            "log": recent.latest(),
        }


def _rows(conn: sqlite3.Connection, sql: str) -> list[dict]:
    return [dict(row) for row in conn.execute(sql, (ROWS,))]
