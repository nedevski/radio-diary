"""Finding songs on Spotify and merging different spellings of the same song."""

import logging
import re
import sqlite3
import threading

from app.db import Database
from app.spotify import KeysRejected, RateLimited, SpotifyClient, SpotifyError, Track
from app.sync import HOUR, now_ms
from app.text import (
    SIMILAR,
    artist_key,
    artist_score,
    clean,
    first_artist,
    short_title,
    title_key,
    title_score,
)

log = logging.getLogger(__name__)

RETRY_UNMATCHED = 30 * 24 * HOUR
RETRY_KEYS_SECONDS = 10 * 60
RETRY_ERROR_SECONDS = 60


def search_texts(artist: str, title: str) -> list[str]:
    """What to search for: the radio's spelling, then the main artist in Latin letters."""
    spelled = re.sub(r'[/,&()"]|\b(?:ft|feat)\b\.?', " ", f"{artist} {title}", flags=re.I)
    spelled = re.sub(r"\s+", " ", spelled).strip()
    latin = f"{clean(first_artist(artist))} {clean(short_title(title))}".strip()
    return [spelled, latin] if latin and latin != spelled.lower() else [spelled]


def best_track(artist: str, title: str, tracks: list[Track]) -> tuple[Track, float] | None:
    """The first track with a similar artist and title. Spotify returns the best ones first."""
    for track in tracks:
        score = min(artist_score(artist, track.artists), title_score(title, track.title))
        if score >= SIMILAR:
            return track, score
    return None


def find_track(spotify: SpotifyClient, artist: str, title: str) -> tuple[Track, float] | None:
    for text in search_texts(artist, title):
        if found := best_track(artist, title, spotify.search(text)):
            return found
    return None


def apply_track(
    conn: sqlite3.Connection, song_id: int, track: Track, status: str, score: float | None = None
) -> int:
    """Save a match. If another song already is this track, merge into it and return its ID."""
    artist, title = track.artists[0], title_key(track.title)
    existing = conn.execute(
        """SELECT id FROM songs WHERE id != :id AND spotify_id IS NOT NULL AND (
            isrc = :isrc OR spotify_id = :track
            OR (artist_key = :artist AND title_key = :title))
        ORDER BY isrc = :isrc DESC, spotify_id = :track DESC, id LIMIT 1""",
        {
            "id": song_id,
            "isrc": track.isrc,
            "track": track.id,
            "artist": artist_key(artist),
            "title": title,
        },
    ).fetchone()
    if existing:
        merge(conn, song_id, existing["id"])
        return existing["id"]
    conn.execute(
        """UPDATE songs SET artist = ?, title = ?, main_artist = ?, artist_key = ?, title_key = ?,
            isrc = ?, spotify_id = ?, cover_url = ?, match_status = ?, match_score = ?,
            next_lookup_at = NULL
        WHERE id = ?""",
        (
            ", ".join(track.artists),
            track.title,
            artist,
            artist_key(artist),
            title,
            track.isrc,
            track.id,
            track.cover_url,
            status,
            score,
            song_id,
        ),
    )
    return song_id


def merge(conn: sqlite3.Connection, song_id: int, into_id: int) -> None:
    """Move all radio names, and with them all plays, to another song."""
    conn.execute("UPDATE radio_names SET song_id = ? WHERE song_id = ?", (into_id, song_id))
    conn.execute(
        """UPDATE songs SET favorited_at = coalesce(favorited_at,
            (SELECT favorited_at FROM songs WHERE id = ?)) WHERE id = ?""",
        (song_id, into_id),
    )
    conn.execute("DELETE FROM songs WHERE id = ?", (song_id,))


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
                WHERE match_status = 'pending'
                    OR (match_status = 'unmatched' AND next_lookup_at <= ?)
                ORDER BY match_status = 'pending' DESC, id LIMIT 1""",
                (now_ms(),),
            ).fetchone()
            if song is None:
                return None
            alias = conn.execute(
                "SELECT search_artist FROM artist_aliases WHERE artist_key = ?",
                (artist_key(song["artist"]),),
            ).fetchone()
        artist = alias["search_artist"] if alias else song["artist"]

        # A song only counts as unmatched after a real answer. Otherwise it stays in the queue.
        try:
            found = find_track(self.spotify, artist, song["title"])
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
                return 0
            if found:
                apply_track(conn, song["id"], found[0], "matched", found[1])
            else:
                conn.execute(
                    "UPDATE songs SET match_status = 'unmatched', next_lookup_at = ? WHERE id = ?",
                    (now_ms() + RETRY_UNMATCHED, song["id"]),
                )
        log.info(
            "%s - %s: %s",
            song["artist"],
            song["title"],
            f"{', '.join(found[0].artists)} - {found[0].title}" if found else "not found",
        )
        return 0
