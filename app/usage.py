"""Counting the requests to other services, for the graphs on the admin page."""

import logging
import sqlite3
import time
from bisect import bisect_right
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.db import Database

log = logging.getLogger(__name__)

SPOTIFY = "Spotify"
DEEZER = "Deezer"
RADIO = "Radio feeds"
SHOWN = (SPOTIFY, DEEZER)  # in the graphs. The radio feeds are only saved.

HOUR = 3600 * 1000
DAY = 24 * HOUR
SLOT = HOUR // 2
WEEK_BARS = 28
WEEK_BAR_HOURS = 6


def count_request(db: Database, service: str) -> None:
    """Add one to the current half hour. A problem here never stops the request itself."""
    slot = int(time.time() * 1000) // SLOT * SLOT
    try:
        with db.connect() as conn:
            conn.execute(
                """INSERT INTO external_requests (started_at, service, requests) VALUES (?, ?, 1)
                ON CONFLICT DO UPDATE SET requests = requests + 1""",
                (slot, service),
            )
    except sqlite3.Error as error:
        log.warning("A request to %s was not counted: %s", service, error)


def requests_last_day(conn: sqlite3.Connection, service: str) -> int:
    since = int(time.time() * 1000) - DAY
    return conn.execute(
        """SELECT coalesce(sum(requests), 0) FROM external_requests
        WHERE service = ? AND started_at > ?""",
        (service, since),
    ).fetchone()[0]


def history(conn: sqlite3.Connection, now: int, timezone: ZoneInfo) -> dict:
    """The last 24 hours per half hour, and the last week per 6 hours, starting at midnight."""
    slot = now // SLOT * SLOT
    day = [slot - number * SLOT for number in reversed(range(48))]

    local = datetime.fromtimestamp(now / 1000, timezone).replace(tzinfo=None)
    block = local.replace(
        hour=local.hour // WEEK_BAR_HOURS * WEEK_BAR_HOURS, minute=0, second=0, microsecond=0
    )
    starts = [
        block - timedelta(hours=number * WEEK_BAR_HOURS) for number in reversed(range(WEEK_BARS))
    ]
    week = [int(start.replace(tzinfo=timezone).timestamp() * 1000) for start in starts]

    first = conn.execute("SELECT min(started_at) FROM external_requests").fetchone()[0]
    counted = now - max(week[0], now if first is None else first)
    return {
        "services": SHOWN,
        "day": {"bars": _bars(conn, day)},
        "week": {
            "bars": _bars(conn, week),
            "days": max(1, counted / DAY),  # with counts, for the average
            "blocks": conn.execute(
                "SELECT count(*) FROM spotify_blocks WHERE started_at >= ?", (week[0],)
            ).fetchone()[0],
        },
    }


def _bars(conn: sqlite3.Connection, starts: list[int]) -> list[dict]:
    bars = [{"start": start, "requests": dict.fromkeys(SHOWN, 0)} for start in starts]
    rows = conn.execute(
        "SELECT started_at, service, requests FROM external_requests WHERE started_at >= ?",
        (starts[0],),
    )
    for started_at, service, requests in rows:
        if service in SHOWN:
            bars[bisect_right(starts, started_at) - 1]["requests"][service] += requests
    return bars
