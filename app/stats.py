"""Counting plays over a period."""

import sqlite3
from datetime import date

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
