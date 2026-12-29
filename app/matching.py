"""Finding songs on Spotify and merging different spellings of the same song."""

import logging
import re
import sqlite3
import threading
from collections.abc import Callable
from statistics import median

from app.db import Database
from app.names import create_song
from app.spotify import KeysRejected, RateLimited, SpotifyClient, SpotifyError, Track
from app.sync import HOUR, now_ms
from app.text import (
    SIMILAR,
    SURE,
    artist_key,
    artist_score,
    clean,
    first_artist,
    main_artist,
    short_title,
    title_key,
    title_score,
)

log = logging.getLogger(__name__)

SAME_LENGTH_SECONDS = 15
RETRY_UNMATCHED = 30 * 24 * HOUR
# After the first and second failed attempt. After the third, the song counts as unmatched.
RETRY_FAILED = (HOUR, 24 * HOUR)
RETRY_KEYS_SECONDS = 10 * 60
# In the background. Spotify also limits the number of searches over a longer time.
SECONDS_BETWEEN_SEARCHES = 5
RETRY_ERROR_SECONDS = 60


def search_texts(artist: str, title: str) -> list[str]:
    """What to search for: the radio's spelling, then the main artist in Latin letters."""
    spelled = re.sub(r'[/,&()"]|\b(?:ft|feat)\b\.?', " ", f"{artist} {title}", flags=re.I)
    spelled = re.sub(r"\s+", " ", spelled).strip()
    latin = f"{clean(first_artist(artist))} {clean(short_title(title))}".strip()
    return [spelled, latin] if latin and latin != spelled.lower() else [spelled]


def best_track(
    artist: str, title: str, tracks: list[Track], length: float | None = None
) -> tuple[Track, float] | None:
    """The track with the most similar artist and title. Of equal ones, Spotify's first.

    If it is only fairly similar, its length also has to be about the one on the radio.
    """
    found = []
    for track in tracks:
        score = min(artist_score(artist, track.artists), title_score(title, track.title))
        if score >= SURE or (score >= SIMILAR and _same_length(track, length)):
            found.append((track, score))
    return max(found, key=lambda match: match[1], default=None)


def _same_length(track: Track, length: float | None) -> bool:
    if track.duration_s is None or length is None:
        return False
    return abs(track.duration_s - length) <= SAME_LENGTH_SECONDS


def find_track(
    spotify: SpotifyClient,
    artist: str,
    title: str,
    length: float | None = None,
    pause: Callable[[], object] = lambda: None,
) -> tuple[Track, float] | None:
    """Search for a song, with a pause before the second search if there is one."""
    tracks = []
    found = None
    for number, text in enumerate(search_texts(artist, title)):
        if number:
            pause()
        tracks += spotify.search(text)
        found = best_track(artist, title, tracks, length)
        if found and found[1] >= SURE:
            break
    return found


def radio_length(conn: sqlite3.Connection, song_id: str) -> float | None:
    """How long a song usually is on the radio, in seconds."""
    lengths = conn.execute(
        """SELECT p.duration_s FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
        WHERE n.song_id = ? AND p.duration_s IS NOT NULL""",
        (song_id,),
    ).fetchall()
    return median(row[0] for row in lengths) if lengths else None


def apply_track(
    conn: sqlite3.Connection, song_id: str, track: Track, status: str, score: float | None = None
) -> str:
    """Save a match. If another song already is this track, merge into it and return its ID."""
    artist, title = track.artists[0], title_key(track.title)
    existing = conn.execute(
        """SELECT id FROM songs WHERE id != :id
            AND (spotify_id IS NOT NULL OR deezer_id IS NOT NULL) AND (
            isrc = :isrc OR spotify_id = :track OR deezer_id = :deezer
            OR (artist_key = :artist AND title_key = :title))
        ORDER BY isrc IS :isrc DESC, spotify_id IS :track DESC, id LIMIT 1""",
        {
            "id": song_id,
            "isrc": track.isrc,
            "track": track.id,
            "deezer": track.deezer_id,
            "artist": artist_key(artist),
            "title": title,
        },
    ).fetchone()
    if existing:
        merge(conn, song_id, existing["id"])
        # The existing song may only have been known on the other service.
        conn.execute(
            """UPDATE songs SET isrc = coalesce(isrc, ?), spotify_id = coalesce(spotify_id, ?),
                deezer_id = coalesce(deezer_id, ?), cover_url = coalesce(cover_url, ?),
                match_status = CASE WHEN ? = 'manual' THEN 'manual' ELSE match_status END
            WHERE id = ?""",
            (track.isrc, track.id, track.deezer_id, track.cover_url, status, existing["id"]),
        )
        return existing["id"]
    conn.execute(
        """UPDATE songs SET artist = ?, title = ?, main_artist = ?, artist_key = ?, title_key = ?,
            isrc = ?, spotify_id = ?, deezer_id = ?, cover_url = ?, match_status = ?,
            match_score = ?, next_lookup_at = NULL, failed_lookups = 0
        WHERE id = ?""",
        (
            ", ".join(track.artists),
            track.title,
            artist,
            artist_key(artist),
            title,
            track.isrc,
            track.id,
            track.deezer_id,
            track.cover_url,
            status,
            score,
            song_id,
        ),
    )
    return song_id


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
    another track, only this name is wrong, so it moves to a song of its own first.
    """
    name = _radio_name(conn, name_id)
    song_id = _separate(conn, name) if name["identified"] else name["song_id"]
    return apply_track(conn, song_id, track, "manual")


def unlink(conn: sqlite3.Connection, name_id: int) -> str:
    """Say that a radio name has no right track, for good. Returns the ID of its song.

    As with links, this is about the whole song if it is not identified yet.
    """
    name = _radio_name(conn, name_id)
    if not name["identified"]:
        conn.execute(
            "UPDATE songs SET match_status = 'manual', next_lookup_at = NULL WHERE id = ?",
            (name["song_id"],),
        )
        return name["song_id"]
    song_id = _separate(conn, name)
    main = main_artist(name["artist_raw"])
    conn.execute(
        """UPDATE songs SET artist = ?, title = ?, main_artist = ?, artist_key = ?, title_key = ?,
            isrc = NULL, spotify_id = NULL, deezer_id = NULL, cover_url = NULL,
            match_status = 'manual', match_score = NULL, next_lookup_at = NULL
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
        """SELECT n.id, n.song_id, n.artist_raw, n.title_raw,
            s.spotify_id IS NOT NULL OR s.deezer_id IS NOT NULL AS identified
        FROM radio_names n JOIN songs s ON s.id = n.song_id WHERE n.id = ?""",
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
        """UPDATE songs SET match_status = 'pending', next_lookup_at = NULL, failed_lookups = 0
        WHERE id = ?""",
        again,
    )
    return len(again)


class Matcher:
    """Looks up new songs one by one in the background."""

    def __init__(self, db: Database, spotify: SpotifyClient):
        self.db = db
        self.spotify = spotify
        self.error: str | None = None  # shown as a warning on every page
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="matching", daemon=True)

    def start(self) -> None:
        if self.spotify.configured:
            self._thread.start()
        else:
            log.info("No Spotify keys, so songs are not matched")

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    def notify(self) -> None:
        """There are new songs."""
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                pause = self.match_next()
            except Exception:
                log.exception("Matching failed")
                pause = RETRY_ERROR_SECONDS
            if pause is None:
                # Nothing to do until new songs arrive. The timeout covers monthly retries.
                if not self._stop.is_set():
                    self._wake.wait(3600)
            elif pause:
                self._stop.wait(pause)

    def match_next(self) -> float | None:
        """Look up one song. Returns the seconds to wait, or None if there are no more songs."""
        with self.db.connect() as conn:
            song = conn.execute(
                """SELECT id, artist, title FROM songs
                WHERE match_status IN ('pending', 'unmatched')
                    AND coalesce(next_lookup_at, 0) <= ?
                ORDER BY match_status = 'pending' DESC, id LIMIT 1""",
                (now_ms(),),
            ).fetchone()
            if song is None:
                return None
            artist = alias_for(conn, song["artist"]) or song["artist"]
            length = radio_length(conn, song["id"])
        try:
            return self._look_up(song, artist, length)
        except sqlite3.OperationalError:
            raise  # about the database, not about this song
        except Exception as error:
            log.warning(
                "%s - %s: failed (%s: %s)",
                song["artist"],
                song["title"],
                type(error).__name__,
                error,
            )
            self._failed(song["id"])
            return SECONDS_BETWEEN_SEARCHES

    def _failed(self, song_id: str) -> None:
        """Try a song again later, so that the others get their turn."""
        with self.db.transaction() as conn:
            failed = conn.execute(
                """UPDATE songs SET failed_lookups = failed_lookups + 1
                WHERE id = ? AND match_status IN ('pending', 'unmatched')
                RETURNING failed_lookups""",
                (song_id,),
            ).fetchone()
            if failed is None:
                return  # linked by hand or merged in the meantime
            if failed[0] <= len(RETRY_FAILED):
                conn.execute(
                    "UPDATE songs SET next_lookup_at = ? WHERE id = ?",
                    (now_ms() + RETRY_FAILED[failed[0] - 1], song_id),
                )
            else:
                self._unmatched(conn, song_id)

    @staticmethod
    def _unmatched(conn: sqlite3.Connection, song_id: str) -> None:
        conn.execute(
            """UPDATE songs SET match_status = 'unmatched', next_lookup_at = ?, failed_lookups = 0
            WHERE id = ?""",
            (now_ms() + RETRY_UNMATCHED, song_id),
        )

    def _look_up(self, song: sqlite3.Row, artist: str, length: float | None) -> float:
        # A song only counts as unmatched after a real answer. Otherwise it stays in the queue.
        try:
            found = find_track(
                self.spotify,
                artist,
                song["title"],
                length,
                pause=lambda: self._stop.wait(SECONDS_BETWEEN_SEARCHES),
            )
        except RateLimited as error:
            log.warning("%s", error)
            return error.seconds
        except KeysRejected as error:
            if self.error is None:
                log.error("%s", error)
            self.error = str(error)
            return RETRY_KEYS_SECONDS
        except SpotifyError as error:
            log.warning("%s", error)
            return RETRY_ERROR_SECONDS
        self.error = None

        with self.db.transaction() as conn:
            # The song may have been linked by hand or merged in the meantime.
            waiting = conn.execute(
                "SELECT 1 FROM songs WHERE id = ? AND match_status IN ('pending', 'unmatched')",
                (song["id"],),
            ).fetchone()
            if not waiting:
                return SECONDS_BETWEEN_SEARCHES
            if found:
                apply_track(conn, song["id"], found[0], "matched", found[1])
            else:
                self._unmatched(conn, song["id"])
        log.info(
            "%s - %s: %s",
            song["artist"],
            song["title"],
            f"{', '.join(found[0].artists)} - {found[0].title}" if found else "not found",
        )
        return SECONDS_BETWEEN_SEARCHES
