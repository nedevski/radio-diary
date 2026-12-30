"""Saving which track a song is, and merging different spellings of the same song."""

import sqlite3
from statistics import median

from app.clock import now_ms
from app.names import create_song
from app.queries import IDENTIFIED
from app.text import artist_key, main_artist, title_key
from app.tracks import Track


def radio_length(conn: sqlite3.Connection, song_id: str) -> float | None:
    """How long a song usually is on the radio, in seconds."""
    lengths = conn.execute(
        """SELECT p.duration_s FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
        WHERE n.song_id = ? AND p.duration_s IS NOT NULL""",
        (song_id,),
    ).fetchall()
    return median(row[0] for row in lengths) if lengths else None


def apply_track(
    conn: sqlite3.Connection,
    song_id: str,
    track: Track,
    status: str,
    score: float | None = None,
    weak: bool = False,
) -> str:
    """Save a match. If another song already is this track, merge into it and return its ID."""
    values = {
        "id": song_id,
        "artist": ", ".join(track.artists),
        "title": track.title,
        "main_artist": track.artists[0],
        "artist_key": artist_key(track.artists[0]),
        "title_key": title_key(track.title),
        "isrc": track.isrc,
        "spotify_id": track.id,
        "deezer_id": track.deezer_id,
        "cover_url": track.cover_url,
        "status": status,
        "score": score,
        "weak": weak,
    }
    existing = conn.execute(
        f"""SELECT s.id, s.weak FROM songs s WHERE s.id != :id AND {IDENTIFIED} AND (
            s.isrc = :isrc OR s.spotify_id = :spotify_id OR s.deezer_id = :deezer_id
            OR (s.artist_key = :artist_key AND s.title_key = :title_key))
        ORDER BY s.isrc IS :isrc DESC, s.spotify_id IS :spotify_id DESC, s.id
        LIMIT 1""",  # noqa: S608 - only fixed text
        values,
    ).fetchone()
    if existing:
        merge(conn, song_id, existing["id"])
        values["id"] = existing["id"]
    if existing and (weak or not existing["weak"]):
        # The existing song only gets what it lacks, as it may only have been known on the other
        # service. Spotify's cover replaces Deezer's, which is often the one of a compilation.
        conn.execute(
            """UPDATE songs SET isrc = coalesce(isrc, :isrc),
                spotify_id = coalesce(spotify_id, :spotify_id),
                deezer_id = coalesce(deezer_id, :deezer_id),
                cover_url = CASE WHEN spotify_id IS NULL AND :spotify_id IS NOT NULL
                    THEN coalesce(:cover_url, cover_url) ELSE coalesce(cover_url, :cover_url) END,
                match_status = CASE WHEN :status = 'manual' THEN 'manual' ELSE match_status END
            WHERE id = :id""",
            values,
        )
    else:
        # A song without a match, or a weak match that is replaced by a better one
        conn.execute(
            """UPDATE songs SET artist = :artist, title = :title, main_artist = :main_artist,
                artist_key = :artist_key, title_key = :title_key, isrc = :isrc,
                spotify_id = :spotify_id, deezer_id = :deezer_id, cover_url = :cover_url,
                match_status = :status, match_score = :score, weak = :weak,
                next_lookup_at = NULL, failed_lookups = 0
            WHERE id = :id""",
            values,
        )
    return values["id"]


def merge(conn: sqlite3.Connection, song_id: str, into_id: str) -> None:
    """Move all radio names, and with them all plays, to another song."""
    conn.execute("UPDATE radio_names SET song_id = ? WHERE song_id = ?", (into_id, song_id))
    conn.execute(
        """UPDATE songs SET favorited_at = coalesce(favorited_at,
            (SELECT favorited_at FROM songs WHERE id = ?)) WHERE id = ?""",
        (song_id, into_id),
    )
    conn.execute("DELETE FROM songs WHERE id = ?", (song_id,))


def link_by_hand(conn: sqlite3.Connection, name_id: int, track: Track) -> str:
    """Say which track a radio name is. Returns the ID of its song.

    A song that is not identified yet gets the track with all its names. If it already has
    another track, only this name is wrong, so it moves to a song of its own first. A weak match
    is uncertain as a whole, so all its names get the track.
    """
    name = _radio_name(conn, name_id)
    certain = name["identified"] and not name["weak"]
    song_id = _separate(conn, name) if certain else name["song_id"]
    return apply_track(conn, song_id, track, "manual")


def unlink(conn: sqlite3.Connection, name_id: int) -> str:
    """Say that a radio name has no right track, for good. Returns the ID of its song.

    As with links, this is about the whole song if it is not identified yet, or weak.
    """
    name = _radio_name(conn, name_id)
    if not name["identified"]:
        conn.execute(
            "UPDATE songs SET match_status = 'manual', next_lookup_at = NULL WHERE id = ?",
            (name["song_id"],),
        )
        return name["song_id"]
    song_id = name["song_id"] if name["weak"] else _separate(conn, name)
    main = main_artist(name["artist_raw"])
    conn.execute(
        """UPDATE songs SET artist = ?, title = ?, main_artist = ?, artist_key = ?, title_key = ?,
            isrc = NULL, spotify_id = NULL, deezer_id = NULL, cover_url = NULL,
            match_status = 'manual', match_score = NULL, weak = 0, next_lookup_at = NULL
        WHERE id = ?""",
        (
            name["artist_raw"],
            name["title_raw"],
            main,
            artist_key(main),
            title_key(name["title_raw"]),
            song_id,
        ),
    )
    return song_id


def _radio_name(conn: sqlite3.Connection, name_id: int) -> sqlite3.Row:
    return conn.execute(
        f"""SELECT n.id, n.song_id, n.artist_raw, n.title_raw, s.weak, {IDENTIFIED} AS identified
        FROM radio_names n JOIN songs s ON s.id = n.song_id
        WHERE n.id = ?""",  # noqa: S608 - only fixed text
        (name_id,),
    ).fetchone()


def _separate(conn: sqlite3.Connection, name: sqlite3.Row) -> str:
    """Give a radio name a song of its own, unless it already has one."""
    others = conn.execute(
        "SELECT 1 FROM radio_names WHERE song_id = ? AND id != ?", (name["song_id"], name["id"])
    ).fetchone()
    if not others:
        return name["song_id"]
    song_id = create_song(conn, name["artist_raw"], name["title_raw"], now_ms())
    conn.execute("UPDATE radio_names SET song_id = ? WHERE id = ?", (song_id, name["id"]))
    return song_id


def alias_for(conn: sqlite3.Connection, artist: str) -> str | None:
    """The name to search for instead, if the artist has one. Guests are ignored if needed."""
    for name in (artist, main_artist(artist)):
        alias = conn.execute(
            "SELECT search_artist FROM artist_aliases WHERE artist_key = ?", (artist_key(name),)
        ).fetchone()
        if alias:
            return alias["search_artist"]
    return None


def save_alias(conn: sqlite3.Connection, radio_artist: str, search_artist: str) -> int:
    """Save an alias. Returns how many unmatched songs will be looked up again."""
    key = artist_key(radio_artist)
    conn.execute(
        """INSERT INTO artist_aliases (artist_key, radio_artist, search_artist) VALUES (?, ?, ?)
        ON CONFLICT DO UPDATE SET radio_artist = excluded.radio_artist,
            search_artist = excluded.search_artist""",
        (key, radio_artist, search_artist),
    )
    unmatched = conn.execute(
        "SELECT id, artist, artist_key FROM songs WHERE match_status = 'unmatched'"
    ).fetchall()
    again = [
        (song["id"],)
        for song in unmatched
        if key in (song["artist_key"], artist_key(song["artist"]))
    ]
    conn.executemany(
        """UPDATE songs SET match_status = 'pending', next_lookup_at = NULL, failed_lookups = 0,
            deezer_checked_at = NULL WHERE id = ?""",
        again,
    )
    return len(again)
