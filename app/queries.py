"""Reading stations, songs and plays for the pages."""

import sqlite3

SONG_COLUMNS = """s.id AS song_id, s.artist, s.title, s.isrc, s.spotify_id, s.cover_url,
    s.match_status, s.favorited_at"""


def song(row: sqlite3.Row) -> dict:
    return {
        "id": row["song_id"],
        "artist": row["artist"],
        "title": row["title"],
        "isrc": row["isrc"],
        "spotify_id": row["spotify_id"],
        "cover_url": row["cover_url"],
        "status": row["match_status"],
        "favourite": row["favorited_at"] is not None,
    }


def stations(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, mount, active FROM stations WHERE deleted_at IS NULL "
        "ORDER BY sort_order, id"
    )
    return [dict(row) | {"active": bool(row["active"])} for row in rows]


def last_sync(conn: sqlite3.Connection) -> int | None:
    return conn.execute("SELECT max(ran_at) FROM sync_runs WHERE ok").fetchone()[0]


def sync_problems(conn: sqlite3.Connection) -> list[dict]:
    """Active stations whose latest sync failed."""
    rows = conn.execute(
        """SELECT st.name AS station, r.error,
            (SELECT max(ran_at) FROM sync_runs WHERE station_id = st.id AND ok) AS last_ok
        FROM stations st JOIN sync_runs r
            ON r.id = (SELECT max(id) FROM sync_runs WHERE station_id = st.id)
        WHERE st.active AND st.deleted_at IS NULL AND NOT r.ok
        ORDER BY st.sort_order, st.id"""
    )
    return [dict(row) for row in rows]


def pending_songs(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT count(*) FROM songs WHERE match_status = 'pending'").fetchone()[0]


def plays(
    conn: sqlite3.Connection,
    *,
    station_id: int | None = None,
    day: str | None = None,
    song_id: int | None = None,
    before: tuple[int, int] | None = None,
    limit: int = 100,
) -> dict:
    """Plays, newest first. "next" continues after the last one, whatever is added meanwhile."""
    where, values = ["st.deleted_at IS NULL"], []
    if station_id is not None:
        where.append("p.station_id = ?")
        values.append(station_id)
    if day is not None:
        where.append("p.local_date = ?")
        values.append(day)
    if song_id is not None:
        where.append("n.song_id = ?")
        values.append(song_id)
    if before is not None:
        where.append("(p.started_at, p.id) < (?, ?)")
        values.extend(before)
    rows = conn.execute(
        f"""SELECT p.id, p.started_at, p.radio_id, p.station_id, st.name AS station,
            n.artist_raw, n.title_raw, {SONG_COLUMNS}
        FROM plays p
        JOIN stations st ON st.id = p.station_id
        JOIN radio_names n ON n.id = p.radio_name_id
        JOIN songs s ON s.id = n.song_id
        WHERE {" AND ".join(where)}
        ORDER BY p.started_at DESC, p.id DESC LIMIT ?""",  # noqa: S608 - only fixed text
        (*values, limit + 1),
    ).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    return {
        "plays": [
            {
                "id": row["id"],
                "started_at": row["started_at"],
                "station_id": row["station_id"],
                "station": row["station"],
                "radio_id": row["radio_id"],
                "radio_name": f"{row['artist_raw']} - {row['title_raw']}",
                "song": song(row),
            }
            for row in rows
        ],
        "next": f"{rows[-1]['started_at']}_{rows[-1]['id']}" if more else None,
    }
