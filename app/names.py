"""Finding the song behind the name and ID a radio station sends."""

import sqlite3
import uuid

from app.feed import Entry
from app.text import (
    SIMILAR,
    artist_key,
    artist_score,
    main_artist,
    match_key,
    title_key,
    title_score,
)


def create_song(conn: sqlite3.Connection, artist: str, title: str, now: int) -> str:
    """Add a song that still has to be looked up."""
    main = main_artist(artist)
    song_id = str(uuid.uuid7())  # sorts by the time it was made
    conn.execute(
        """INSERT INTO songs (id, artist, title, main_artist, artist_key, title_key, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (song_id, artist, title, main, artist_key(main), title_key(title), now),
    )
    return song_id


def resolve(conn: sqlite3.Connection, station_id: int, entry: Entry, now: int) -> sqlite3.Row:
    """Return the radio name (id, song_id) for a feed entry, adding what is new."""
    key = match_key(entry.artist, entry.title)
    name = conn.execute(
        "SELECT id, song_id FROM radio_names WHERE match_key = ?", (key,)
    ).fetchone()
    if name is None:
        song_id = _song_by_radio_id(conn, station_id, entry)
        if song_id is None:
            song_id = create_song(conn, entry.artist, entry.title, now)
        name = conn.execute(
            """INSERT INTO radio_names (song_id, artist_raw, title_raw, match_key)
            VALUES (?, ?, ?, ?) RETURNING id, song_id""",
            (song_id, entry.artist, entry.title, key),
        ).fetchone()
    if entry.radio_id:
        conn.execute(
            """INSERT INTO station_song_ids (station_id, radio_id, radio_name_id) VALUES (?, ?, ?)
            ON CONFLICT DO UPDATE SET radio_name_id = excluded.radio_name_id""",
            (station_id, entry.radio_id, name["id"]),
        )
    return name


def _song_by_radio_id(conn: sqlite3.Connection, station_id: int, entry: Entry) -> str | None:
    """A known ID with a new spelling. Something must still be similar, as IDs may be reused."""
    known = conn.execute(
        """SELECT n.song_id, n.artist_raw, n.title_raw
        FROM station_song_ids i JOIN radio_names n ON n.id = i.radio_name_id
        WHERE i.station_id = ? AND i.radio_id = ?""",
        (station_id, entry.radio_id),
    ).fetchone()
    if known and (
        title_score(entry.title, known["title_raw"]) >= SIMILAR
        and artist_score(entry.artist, [known["artist_raw"]]) >= 0.5
    ):
        return known["song_id"]
    return None
