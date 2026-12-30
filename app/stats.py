"""Counting plays over a period."""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.queries import SONG_COLUMNS, song


def period_filter(
    station_id: int | None, start: date | None = None, end: date | None = None
) -> tuple[str, list]:
    """SQL conditions for plays "p". Without a station, all stations that are not deleted."""
    where, values = ["p.station_id IN (SELECT id FROM stations WHERE deleted_at IS NULL)"], []
    if station_id is not None:
        where = ["p.station_id = ?"]
        values.append(station_id)
    if start is not None:
        where.append("p.local_date >= ?")
        values.append(start.isoformat())
    if end is not None:
        where.append("p.local_date <= ?")
        values.append(end.isoformat())
    return " AND ".join(where), values


def top_songs(
    conn: sqlite3.Connection,
    station_id: int | None,
    start: date | None = None,
    end: date | None = None,
    *,
    limit: int = 10,
    offset: int = 0,
) -> list[dict]:
    where, values = period_filter(station_id, start, end)
    rows = conn.execute(
        f"""SELECT t.plays, t.last_played, {SONG_COLUMNS}
        FROM (
            SELECT n.song_id, count(*) AS plays, max(p.started_at) AS last_played
            FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
            WHERE {where} GROUP BY n.song_id
            ORDER BY plays DESC, last_played DESC, n.song_id LIMIT ? OFFSET ?
        ) t JOIN songs s ON s.id = t.song_id
        ORDER BY t.plays DESC, t.last_played DESC, s.id""",  # noqa: S608 - only fixed text
        (*values, limit, offset),
    )
    return [
        {"plays": row["plays"], "last_played": row["last_played"], "song": song(row)}
        for row in rows
    ]


BUCKETS = ("day", "week", "month")
MAX_BARS = 750
NEW_SONGS_AFTER_DAYS = 30
BUCKET_SQL = {
    "day": "p.local_date",
    "week": "date(p.local_date, 'weekday 0', '-6 days')",  # the Monday
    "month": "substr(p.local_date, 1, 7) || '-01'",
}


@dataclass(frozen=True)
class Period:
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def as_json(self) -> dict:
        return {"from": self.start.isoformat(), "to": self.end.isoformat()}


def bucket_start(day: date, size: str) -> date:
    if size == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if size == "month" else day


def bucket_end(start: date, size: str) -> date:
    if size == "week":
        return start + timedelta(days=6)
    if size == "month":
        return bucket_start(start + timedelta(days=31), "month") - timedelta(days=1)
    return start


def allowed_buckets(period: Period) -> list[str]:
    """Bar sizes that do not give an unreadable number of bars."""
    days = {"day": 1, "week": 7, "month": 28}
    return [size for size in BUCKETS if period.days / days[size] <= MAX_BARS] or ["month"]


def default_bucket(period: Period) -> str:
    if period.days <= 31:
        return "day"
    return "week" if period.days <= 366 else "month"


def data_start(conn: sqlite3.Connection, station_id: int | None) -> date | None:
    where, values = period_filter(station_id)
    first = conn.execute(
        f"SELECT min(p.local_date) FROM plays p WHERE {where}",  # noqa: S608
        values,
    ).fetchone()[0]
    return date.fromisoformat(first) if first else None


def buckets(
    conn: sqlite3.Connection,
    station_id: int | None,
    period: Period,
    size: str,
    today: date,
    timezone: ZoneInfo,
    song_id: str | None = None,
) -> list[dict]:
    """One entry per bar, including empty ones."""
    where, values = period_filter(station_id, period.start, period.end)
    if song_id is not None:
        where += " AND n.song_id = ?"
        values.append(song_id)
    # With a single max(), SQLite takes song_id from the row that has the maximum.
    rows = conn.execute(
        f"""SELECT t.bucket, t.plays, t.songs, t.top_plays, s.artist, s.title FROM (
            SELECT bucket, sum(plays) AS plays, count(*) AS songs, max(plays) AS top_plays, song_id
            FROM (
                SELECT {BUCKET_SQL[size]} AS bucket, n.song_id, count(*) AS plays
                FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
                WHERE {where} GROUP BY bucket, n.song_id
            ) GROUP BY bucket
        ) t JOIN songs s ON s.id = t.song_id""",  # noqa: S608 - only fixed text
        values,
    )
    found = {row["bucket"]: row for row in rows}
    first_day = data_start(conn, station_id)
    gaps = _gaps(conn, station_id, period, timezone)

    result = []
    start = bucket_start(period.start, size)
    while start <= period.end:
        end = bucket_end(start, size)
        row = found.get(start.isoformat())
        result.append(
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "plays": row["plays"] if row else 0,
                "songs": row["songs"] if row else 0,
                "top": row
                and {"artist": row["artist"], "title": row["title"], "plays": row["top_plays"]},
                "no_data": first_day is None or end < first_day,
                "partial": start < period.start
                or end > period.end
                or end >= today
                or (first_day is not None and start <= first_day <= end),
                "gaps": sorted({name for name, a, b in gaps if a <= end and b >= start}),
            }
        )
        start = end + timedelta(days=1)
    return result


def _gaps(
    conn: sqlite3.Connection, station_id: int | None, period: Period, timezone: ZoneInfo
) -> list[tuple[str, date, date]]:
    """Times when songs may have been missed: station, first day, last day."""
    rows = conn.execute(
        """SELECT st.name, r.gap_from, r.gap_to FROM sync_runs r
        JOIN stations st ON st.id = r.station_id
        WHERE r.gap_from IS NOT NULL AND st.deleted_at IS NULL AND (? IS NULL OR st.id = ?)""",
        (station_id, station_id),
    )

    def day(moment: int) -> date:
        return datetime.fromtimestamp(moment / 1000, timezone).date()

    gaps = [(row["name"], day(row["gap_from"]), day(row["gap_to"])) for row in rows]
    return [gap for gap in gaps if gap[1] <= period.end and gap[2] >= period.start]


def totals(conn: sqlite3.Connection, station_id: int | None, period: Period) -> dict:
    where, values = period_filter(station_id, period.start, period.end)
    row = conn.execute(
        f"""SELECT coalesce(sum(t.plays), 0) AS plays, count(*) AS songs,
            count(DISTINCT s.artist_key) AS artists
        FROM (
            SELECT n.song_id, count(*) AS plays
            FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
            WHERE {where} GROUP BY n.song_id
        ) t JOIN songs s ON s.id = t.song_id""",  # noqa: S608 - only fixed text
        values,
    ).fetchone()
    return dict(row)


def previous_totals(
    conn: sqlite3.Connection, station_id: int | None, period: Period
) -> dict | None:
    """The same number of days just before, if there is data for all of them."""
    end = period.start - timedelta(days=1)
    previous = Period(end - timedelta(days=period.days - 1), end)
    first_day = data_start(conn, station_id)
    # The first day itself is incomplete.
    if first_day is None or previous.start <= first_day:
        return None
    return previous.as_json() | totals(conn, station_id, previous)


def music_time(conn: sqlite3.Connection, period: Period, timezone: ZoneInfo) -> list[dict]:
    """How many seconds of the period each station played songs, and how many the app knows about.

    Only the time from the first play to the last sync counts, without the gaps. A song ends when
    the next one starts, as stations often fade songs early.
    """

    def midnight(day: date) -> int:
        return int(datetime.combine(day, datetime.min.time(), timezone).timestamp() * 1000)

    first, last = midnight(period.start), midnight(period.end + timedelta(days=1))
    stations = conn.execute(
        """SELECT id, (SELECT min(started_at) FROM plays WHERE station_id = st.id) AS first_play,
            max(coalesce(last_entry_at, 0), coalesce(
                (SELECT max(ran_at) FROM sync_runs WHERE station_id = st.id AND ok), 0
            )) AS known_until
        FROM stations st WHERE deleted_at IS NULL ORDER BY sort_order, id"""
    ).fetchall()
    result = []
    for station in stations:
        music = total = 0
        if station["first_play"] is not None:
            start = max(first, station["first_play"])
            end = min(last, station["known_until"])
            if start < end:
                music = _music(conn, station["id"], start, end)
                total = end - start - _unknown(conn, station["id"], start, end)
        result.append(
            {
                "station": station["id"],
                "music_s": round(music / 1000),
                "total_s": round(total / 1000),
            }
        )
    return result


def _music(conn: sqlite3.Connection, station_id: int, start: int, end: int) -> float:
    """Milliseconds of songs, with the part after the start of a song that began before it."""
    return conn.execute(
        """SELECT coalesce(sum(max(0, min(ends_at, next_at) - max(started_at, :start))), 0) FROM (
            SELECT started_at, started_at + duration_s * 1000 AS ends_at,
                lead(started_at, 1, :end) OVER (ORDER BY started_at) AS next_at
            FROM plays WHERE station_id = :station AND started_at < :end AND started_at >= (
                SELECT max(started_at) FROM plays WHERE station_id = :station
                    AND started_at <= :start
            )
        )""",
        {"station": station_id, "start": start, "end": end},
    ).fetchone()[0]


def _unknown(conn: sqlite3.Connection, station_id: int, start: int, end: int) -> float:
    """Milliseconds in gaps. The song before a gap is known, so the gap starts after it."""
    return conn.execute(
        """SELECT coalesce(sum(max(0, min(gap_to, :end) - max(gap_from, song_end, :start))), 0)
        FROM (
            SELECT gap_from, gap_to, coalesce((
                SELECT started_at + coalesce(duration_s, 0) * 1000 FROM plays
                WHERE station_id = r.station_id AND started_at <= r.gap_from
                ORDER BY started_at DESC LIMIT 1
            ), 0) AS song_end
            FROM sync_runs r WHERE station_id = :station AND gap_from < :end AND gap_to > :start
        )""",
        {"station": station_id, "start": start, "end": end},
    ).fetchone()[0]


def top_artists(
    conn: sqlite3.Connection, station_id: int | None, period: Period, limit: int = 10
) -> list[dict]:
    where, values = period_filter(station_id, period.start, period.end)
    rows = conn.execute(
        f"""SELECT max(s.main_artist) AS artist, sum(t.plays) AS plays, count(*) AS songs
        FROM (
            SELECT n.song_id, count(*) AS plays
            FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
            WHERE {where} GROUP BY n.song_id
        ) t JOIN songs s ON s.id = t.song_id
        GROUP BY s.artist_key ORDER BY plays DESC, songs DESC, s.artist_key
        LIMIT ?""",  # noqa: S608 - only fixed text
        (*values, limit),
    )
    return [dict(row) for row in rows]


def new_songs(
    conn: sqlite3.Connection, station_id: int | None, period: Period, limit: int = 10
) -> dict:
    """Songs heard for the first time. In the first weeks every song is new, so they don't count."""
    first_day = data_start(conn, station_id)
    if first_day is None:
        return {"available_from": None, "count": None, "songs": []}
    available_from = first_day + timedelta(days=NEW_SONGS_AFTER_DAYS)
    if period.end < available_from:
        return {"available_from": available_from.isoformat(), "count": None, "songs": []}
    where, values = period_filter(station_id)
    rows = conn.execute(
        f"""SELECT count(*) OVER () AS total, t.first_played, {SONG_COLUMNS} FROM (
            SELECT n.song_id, min(p.started_at) AS first_played, min(p.local_date) AS first_day
            FROM plays p JOIN radio_names n ON n.id = p.radio_name_id
            WHERE {where} GROUP BY n.song_id HAVING first_day BETWEEN ? AND ?
        ) t JOIN songs s ON s.id = t.song_id
        ORDER BY t.first_played DESC LIMIT ?""",  # noqa: S608 - only fixed text
        (*values, max(period.start, available_from).isoformat(), period.end.isoformat(), limit),
    ).fetchall()
    return {
        "available_from": available_from.isoformat(),
        "count": rows[0]["total"] if rows else 0,
        "songs": [{"first_played": row["first_played"], "song": song(row)} for row in rows],
    }


def heatmap(conn: sqlite3.Connection, song_id: str) -> list[list[int]]:
    """How often a song was played per weekday (Monday first) and hour, on all stations."""
    where, values = period_filter(None)
    plays = [[0] * 24 for _ in range(7)]
    for weekday, hour, count in conn.execute(
        f"""SELECT strftime('%w', p.local_date), p.local_hour, count(*)
        FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
        WHERE {where} AND n.song_id = ? GROUP BY 1, 2""",  # noqa: S608 - only fixed text
        (*values, song_id),
    ):
        plays[(int(weekday) - 1) % 7][hour] = count
    return plays
