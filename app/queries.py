"""Reading stations, songs and plays for the pages."""

import json
import sqlite3
from collections import Counter
from pathlib import Path

# A song counts as failed after this many failed lookups in a row. A real answer starts again at 0.
ATTEMPTS = 3
# Whether the song "s" is known on Spotify or Deezer
IDENTIFIED = "(s.spotify_id IS NOT NULL OR s.deezer_id IS NOT NULL)"
# How far the match of a song is, which is the shape in the song list. A weak match stays weak until
# it is confirmed, also if Spotify has the track. Among songs without a Spotify ID, "no_link" still
# has to be looked up, also after an error, and "not_on_spotify" is only tried again in a month.
STATES = (
    "complete",
    "waiting",
    "waiting_spotify",
    "error",
    "failed",
    "review",
    "weak",
    "no_link",
    "not_on_spotify",
    "no_match",
)
STATE = f"""CASE
    WHEN NOT {IDENTIFIED} THEN CASE
        WHEN s.match_status = 'manual' THEN 'no_match'
        WHEN s.match_status = 'pending' AND s.failed_lookups > 0 THEN 'error'
        WHEN s.match_status = 'pending' AND s.deezer_checked_at IS NOT NULL THEN 'waiting_spotify'
        WHEN s.match_status = 'pending' THEN 'waiting'
        WHEN s.failed_lookups >= {ATTEMPTS} THEN 'failed'
        ELSE 'review' END
    WHEN s.weak THEN 'weak'
    WHEN s.spotify_id IS NOT NULL THEN 'complete'
    WHEN s.isrc IS NULL
        OR (s.next_lookup_at IS NOT NULL AND s.failed_lookups % {ATTEMPTS} = 0)
        THEN 'not_on_spotify'
    ELSE 'no_link' END"""
SONG_COLUMNS = f"""s.id AS song_id, s.artist, s.title, s.isrc, s.spotify_id, s.deezer_id,
    s.cover_url, s.favorited_at,
    s.spotify_id IS NULL AND s.deezer_id IS NOT NULL AND s.next_lookup_at IS NOT NULL
        AS not_on_spotify,
    s.failed_lookups > 0 AS failed, {STATE} AS state"""
# The stations that have a logo, by mount
LOGOS = {file.stem for file in (Path(__file__).parent / "static" / "logos").glob("*.svg")}


def song(row: sqlite3.Row) -> dict:
    return {
        "id": row["song_id"],
        "artist": row["artist"],
        "title": row["title"],
        "isrc": row["isrc"],
        "spotify_id": row["spotify_id"],
        "deezer_id": row["deezer_id"],
        "cover_url": row["cover_url"],
        "not_on_spotify": bool(row["not_on_spotify"]),
        "state": row["state"],
        "failed": bool(row["failed"]),
        "favourite": row["favorited_at"] is not None,
    }


def station_logo(mount: str) -> str | None:
    """The address of the logo that comes with the app. Only the default stations have one."""
    return f"static/logos/{mount}.svg" if mount in LOGOS else None


def stations(conn: sqlite3.Connection) -> list[dict]:
    """The stations that are not deleted, with the day of their first play."""
    rows = conn.execute(
        """SELECT id, name, mount, active,
            (SELECT min(local_date) FROM plays WHERE station_id = st.id) AS first_day
        FROM stations st WHERE deleted_at IS NULL ORDER BY sort_order, id"""
    )
    return [
        dict(row) | {"active": bool(row["active"]), "logo": station_logo(row["mount"])}
        for row in rows
    ]


def last_sync(conn: sqlite3.Connection) -> int | None:
    # The index finds the last one of each station, without reading all runs of a month.
    return conn.execute(
        """SELECT max((SELECT max(ran_at) FROM sync_runs WHERE station_id = st.id AND ok))
        FROM stations st"""
    ).fetchone()[0]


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


def song_counts(conn: sqlite3.Connection) -> dict:
    """How many songs there are, are matched, have a Spotify link, and have each status."""
    row = conn.execute(
        f"""SELECT count(*) AS total, count(s.spotify_id) AS with_spotify,
            count(*) FILTER (WHERE {IDENTIFIED}) AS matched
        FROM songs s"""  # noqa: S608 - only fixed text
    ).fetchone()
    found = conn.execute(
        f"SELECT {STATE} AS state, count(*) FROM songs s GROUP BY 1"  # noqa: S608 - only fixed text
    )
    return dict(row) | {"states": dict.fromkeys(STATES, 0) | dict(found.fetchall())}


def plays(
    conn: sqlite3.Connection,
    *,
    station_id: int | None = None,
    day: str | None = None,
    song_id: str | None = None,
    artist: str | None = None,
    names: list[int] | None = None,
    state: str | None = None,
    before: tuple[int, int] | None = None,
    limit: int = 100,
) -> dict:
    """Plays, newest first. "next" continues after the last one, whatever is added meanwhile.

    "artist" is the key of a main artist, and "names" are the IDs of radio names.
    """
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
    if artist is not None:
        where.append(
            """p.radio_name_id IN (SELECT n.id FROM radio_names n
                JOIN songs s ON s.id = n.song_id WHERE s.artist_key = ?)"""
        )
        values.append(artist)
    if names is not None:
        where.append("p.radio_name_id IN (SELECT value FROM json_each(?))")
        values.append(json.dumps(names))
    if state == "complete":
        # Most plays, so it is faster to go through them from the newest.
        where.append(f"{STATE} = ?")
        values.append(state)
    elif state is not None:
        # Few songs, so their plays are looked up instead of going through all plays.
        where.append(
            f"""p.radio_name_id IN (SELECT n.id FROM radio_names n
                JOIN songs s ON s.id = n.song_id WHERE {STATE} = ?)"""  # noqa: S608 - only fixed text
        )
        values.append(state)
    if before is not None:
        where.append("(p.started_at, p.id) < (?, ?)")
        values.extend(before)
    rows = conn.execute(
        f"""SELECT p.id, p.started_at, p.station_id, st.name AS station,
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
                "radio_name": f"{row['artist_raw']} - {row['title_raw']}",
                "song": song(row),
            }
            for row in rows
        ],
        "next": f"{rows[-1]['started_at']}_{rows[-1]['id']}" if more else None,
    }


def one_song(conn: sqlite3.Connection, song_id: str) -> dict | None:
    row = conn.execute(
        f"SELECT {SONG_COLUMNS} FROM songs s WHERE s.id = ?",  # noqa: S608 - only fixed text
        (song_id,),
    ).fetchone()
    return song(row) if row else None


def artist_name(conn: sqlite3.Connection, key: str) -> str | None:
    """One spelling of a main artist."""
    return conn.execute(
        "SELECT max(main_artist) FROM songs WHERE artist_key = ?", (key,)
    ).fetchone()[0]


def song_details(conn: sqlite3.Connection, song_id: str) -> dict | None:
    """A song with its plays per station and the names the radio uses for it."""
    found = one_song(conn, song_id)
    if found is None:
        return None
    played = conn.execute(
        """SELECT st.id, st.name, count(*) AS plays, max(p.started_at) AS last_played
        FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
        JOIN stations st ON st.id = p.station_id
        WHERE n.song_id = ? AND st.deleted_at IS NULL
        GROUP BY st.id ORDER BY plays DESC, st.sort_order, st.id""",
        (song_id,),
    )
    names = conn.execute(
        """SELECT n.id, n.artist_raw AS artist, n.title_raw AS title,
            (SELECT count(*) FROM plays p JOIN stations st ON st.id = p.station_id
                WHERE p.radio_name_id = n.id AND st.deleted_at IS NULL) AS plays
        FROM radio_names n WHERE n.song_id = ? ORDER BY plays DESC, n.id""",
        (song_id,),
    )
    return {
        "song": found,
        "stations": [dict(station) for station in played],
        "names": [dict(name) for name in names],
    }


def favourites(conn: sqlite3.Connection) -> list[dict]:
    """Favourite songs, the latest played first, with when and where that was."""
    # CROSS JOIN makes SQLite start with the few favourites, and not with all plays.
    rows = conn.execute(
        f"""WITH played AS (
            SELECT n.song_id, p.started_at, st.id AS station_id, st.name AS station,
                count(*) OVER song AS plays,
                row_number() OVER (song ORDER BY p.started_at DESC, p.id DESC) AS number
            FROM songs f CROSS JOIN radio_names n ON n.song_id = f.id
            CROSS JOIN plays p ON p.radio_name_id = n.id
            JOIN stations st ON st.id = p.station_id
            WHERE f.favorited_at IS NOT NULL AND st.deleted_at IS NULL
            WINDOW song AS (PARTITION BY n.song_id)
        )
        SELECT t.started_at, t.station_id, t.station, coalesce(t.plays, 0) AS plays,
            {SONG_COLUMNS}
        FROM songs s LEFT JOIN played t ON t.song_id = s.id AND t.number = 1
        WHERE s.favorited_at IS NOT NULL
        ORDER BY t.started_at DESC, s.id"""  # noqa: S608 - only fixed text
    )
    return [
        {
            "song": song(row),
            "plays": row["plays"],
            "last_played": row["started_at"],
            "station_id": row["station_id"],
            "station": row["station"],
        }
        for row in rows
    ]


def set_favourite(conn: sqlite3.Connection, song_id: str, now: int | None) -> bool:
    """Save when the song became a favourite, or None. Returns False if there is no such song."""
    return bool(
        conn.execute("UPDATE songs SET favorited_at = ? WHERE id = ?", (now, song_id)).rowcount
    )


def unmatched_songs(
    conn: sqlite3.Connection,
    limit: int,
    offset: int = 0,
    *,
    station_id: int | None = None,
    pending: bool = False,
) -> dict:
    """Songs that were not found on Spotify, by station and then the most played first.

    A song is listed once, under the station that plays it most. With a station, only its songs
    and plays count. "pending" adds the songs that still have to be looked up.
    """
    counts = conn.execute(
        """SELECT n.song_id, p.station_id, min(n.id) AS name_id, count(*) AS plays
        FROM songs s JOIN radio_names n ON n.song_id = s.id
        JOIN plays p ON p.radio_name_id = n.id JOIN stations st ON st.id = p.station_id
        WHERE s.match_status IN ('unmatched', ?) AND st.deleted_at IS NULL
        GROUP BY n.song_id, p.station_id ORDER BY plays DESC, st.sort_order, st.id""",
        ("pending" if pending else "unmatched",),
    ).fetchall()
    found: dict[int, dict] = {}
    for row in counts:
        if station_id is not None and row["station_id"] != station_id:
            continue
        # The first row of a song is the station that plays it most.
        entry = found.setdefault(row["song_id"], dict(row) | {"plays": 0})
        entry["plays"] += row["plays"]

    order = [station["id"] for station in stations(conn)]
    per_station = Counter(row["station_id"] for row in counts)
    entries = sorted(
        found.values(),
        key=lambda e: (order.index(e["station_id"]), -e["plays"], e["song_id"]),
    )
    return {
        "songs": [
            {
                "song": one_song(conn, entry["song_id"]),
                "station_id": entry["station_id"],
                "plays": entry["plays"],
                "name_id": entry["name_id"],
            }
            for entry in entries[offset : offset + limit]
        ],
        "total": len(entries),
        "all": len({row["song_id"] for row in counts}),
        "stations": [{"id": station, "songs": per_station[station]} for station in order],
    }


def station_health(conn: sqlite3.Connection, since: int) -> list[dict]:
    """Per station: identified songs, the last sync, and failures and gaps after "since"."""
    songs = {
        row["station_id"]: row
        for row in conn.execute(
            f"""SELECT station_id, count(*) AS songs, sum(identified) AS matched FROM (
                SELECT DISTINCT t.station_id, s.id, {IDENTIFIED} AS identified
                FROM (SELECT DISTINCT station_id, radio_name_id FROM plays) t
                JOIN radio_names n ON n.id = t.radio_name_id JOIN songs s ON s.id = n.song_id
            ) GROUP BY station_id"""  # noqa: S608 - only fixed text
        )
    }
    gaps = conn.execute(
        """SELECT station_id, gap_from, gap_to FROM sync_runs
        WHERE gap_from IS NOT NULL AND ran_at >= ? ORDER BY gap_from DESC""",
        (since,),
    ).fetchall()
    runs = conn.execute(
        """SELECT st.id, st.name, st.active, last.error,
            (SELECT max(ran_at) FROM sync_runs WHERE station_id = st.id AND ok) AS last_ok,
            (SELECT count(*) FROM sync_runs WHERE station_id = st.id AND NOT ok AND ran_at >= ?)
                AS failures
        FROM stations st LEFT JOIN sync_runs last
            ON last.id = (SELECT max(id) FROM sync_runs WHERE station_id = st.id)
        WHERE st.deleted_at IS NULL ORDER BY st.sort_order, st.id""",
        (since,),
    ).fetchall()
    return [
        dict(run)
        | {
            "active": bool(run["active"]),
            "songs": songs[run["id"]]["songs"] if run["id"] in songs else 0,
            "matched": songs[run["id"]]["matched"] if run["id"] in songs else 0,
            "gaps": [
                {"from": gap["gap_from"], "to": gap["gap_to"]}
                for gap in gaps
                if gap["station_id"] == run["id"]
            ],
        }
        for run in runs
    ]
