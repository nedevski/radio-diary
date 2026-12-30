"""The background thread that looks up songs on Spotify or Deezer."""

import logging
import sqlite3
import threading
from dataclasses import replace
from math import inf

from app.clock import DAY, HOUR, now_ms
from app.db import Database
from app.deezer import DeezerClient, DeezerError
from app.links import alias_for, apply_track, radio_length
from app.matching import Match, deezer_texts, find_track, search_texts
from app.queries import ATTEMPTS
from app.spotify import KeysRejected, RateLimited, SpotifyClient, SpotifyError

log = logging.getLogger(__name__)

RETRY_UNMATCHED = 30 * DAY
# After the first and second failed attempt. After the third, the song counts as failed.
RETRY_FAILED = (HOUR, DAY)
RETRY_KEYS_SECONDS = 10 * 60
RETRY_ERROR_SECONDS = 60
ERRORS_IN_A_ROW = 3  # then Spotify is down, and is left alone for as long as after wrong keys
# Songs are looked up on Deezer if Spotify cannot be used for longer than this.
SHORT_WAIT_SECONDS = 5 * 60
DEEZER_SECONDS = 1  # between two songs
DEEZER_RESULTS = 25

# Identified on Deezer, but without the Spotify ID that is needed to play it
WITHOUT_LINK = "s.deezer_id IS NOT NULL AND s.spotify_id IS NULL"
WEAK = f"{WITHOUT_LINK} AND s.weak AND s.match_status = 'matched'"
# What Spotify is used for: a search by name, or only the link of a song with a known ISRC
TO_SEARCH = f"(s.match_status IN ('pending', 'unmatched') OR ({WEAK}))"
TO_LINK = f"({WITHOUT_LINK} AND s.isrc IS NOT NULL)"
DUE = "coalesce(s.next_lookup_at, 0) <= ?"
SONG = "SELECT s.id, s.artist, s.title, s.isrc, s.deezer_id, s.match_status, s.weak FROM songs s"


class Matcher:
    """Looks up songs one by one in the background.

    Spotify comes first. While it cannot be used, new songs are looked up on Deezer, and get
    their Spotify ID later, or as soon as the owner opens or plays them.
    """

    def __init__(self, db: Database, spotify: SpotifyClient, deezer: DeezerClient):
        self.db = db
        self.spotify = spotify
        self.deezer = deezer
        self.error: str | None = None  # shown as a warning on every page
        self._paused_until = 0  # in milliseconds
        self._errors = 0  # in a row
        self._opening = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="matching", daemon=True)

    def start(self) -> None:
        if not self.spotify.configured:
            log.info("No Spotify keys, so songs are only looked up on Deezer")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    def notify(self) -> None:
        """There are new songs."""
        self._wake.set()

    @property
    def spotify_wait(self) -> float:
        """The seconds until Spotify can be used. 0 if it can be used now."""
        if not self.spotify.configured:
            return inf
        until = max(self._paused_until, self.spotify.blocked_until or 0)
        return max(0, until - now_ms()) / 1000

    @property
    def uses_deezer(self) -> bool:
        return self.spotify_wait > SHORT_WAIT_SECONDS

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                pause = self.match_next()
            except Exception:
                log.exception("Matching failed")
                pause = RETRY_ERROR_SECONDS
            if pause is None:
                # Nothing to do until new songs arrive or Spotify can be used again. The timeout
                # also covers monthly retries.
                if not self._stop.is_set():
                    self._wake.wait(min(3600, self.spotify_wait or 3600))
            elif pause:
                self._stop.wait(pause)

    def match_next(self) -> float | None:
        """Look up one song. Returns the seconds to wait, or None if there are no more songs."""
        if self.uses_deezer:
            next_song, look_up, pause = (
                self._next_for_deezer,
                self._look_up_on_deezer,
                DEEZER_SECONDS,
            )
        elif wait := self.spotify_wait:
            return wait
        else:
            next_song, look_up, pause = self._next_for_spotify, self._look_up_on_spotify, 0
        with self.db.connect() as conn:
            song = next_song(conn)
        if song is None:
            return None
        try:
            look_up(song)
        except sqlite3.OperationalError:
            raise  # about the database, not about this song
        except SpotifyError as error:
            return self._spotify_failed(error)
        except DeezerError as error:
            log.warning("%s", error)
            return RETRY_ERROR_SECONDS
        except Exception as error:
            log.warning(
                "%s - %s: failed (%s: %s)",
                song["artist"],
                song["title"],
                type(error).__name__,
                error,
            )
            self._failed(song)
        return pause

    def add_spotify_link(self, song_id: str) -> str:
        """Look up a song that the owner opened or plays, before all others, if it has no
        Spotify ID yet. Returns its ID, which is another one if it was merged."""
        with self._opening:  # opening and playing a song at once is one lookup
            with self.db.connect() as conn:
                song = conn.execute(
                    f"{SONG} WHERE s.id = ? AND {TO_LINK} AND {DUE}",
                    (song_id, now_ms()),
                ).fetchone()
            if song is None or self.spotify_wait:
                return song_id
            try:
                return self._look_up_on_spotify(song)
            except SpotifyError as error:
                self._spotify_failed(error)
                return song_id

    def _spotify_failed(self, error: SpotifyError) -> float:
        """Remember how long Spotify cannot be used. Returns the seconds until the next lookup."""
        if isinstance(error, KeysRejected):
            if self.error is None:
                log.error("%s", error)
            self.error = str(error)
            seconds = RETRY_KEYS_SECONDS
        else:
            log.warning("%s", error)
            if isinstance(error, RateLimited):
                seconds = error.seconds
            else:
                self._errors += 1
                if self._errors < ERRORS_IN_A_ROW:
                    return RETRY_ERROR_SECONDS
                seconds = RETRY_KEYS_SECONDS
        self._paused_until = now_ms() + seconds * 1000
        return 0 if self.uses_deezer else seconds

    @staticmethod
    def _next_for_deezer(conn: sqlite3.Connection) -> sqlite3.Row | None:
        return conn.execute(
            f"""{SONG} WHERE s.match_status = 'pending' AND s.deezer_checked_at IS NULL
                AND {DUE} ORDER BY s.id LIMIT 1""",
            (now_ms(),),
        ).fetchone()

    @staticmethod
    def _next_for_spotify(conn: sqlite3.Connection) -> sqlite3.Row | None:
        """Songs without a match first, then weak ones, then those that only lack the link."""
        now = now_ms()
        return (
            conn.execute(
                f"""{SONG} WHERE {TO_SEARCH} AND {DUE}
                ORDER BY s.match_status = 'pending' DESC, s.match_status = 'unmatched' DESC, s.id
                LIMIT 1""",
                (now,),
            ).fetchone()
            or conn.execute(
                f"""{SONG} WHERE {TO_LINK} AND {DUE}
                ORDER BY (SELECT count(*) FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
                    WHERE n.song_id = s.id) DESC, s.id
                LIMIT 1""",  # noqa: S608 - only fixed text
                (now,),
            ).fetchone()
        )

    @staticmethod
    def pending_on_spotify(conn: sqlite3.Connection) -> dict:
        """The songs that Spotify would be asked about now, and the most requests they can take.

        A search by name has up to two texts. A known ISRC takes one request, for a weak match
        only if the search finds nothing. So each song takes at least one.
        """
        row = conn.execute(
            f"""SELECT count(*) AS songs,
                coalesce(sum(2 * {TO_SEARCH} + (s.isrc IS NOT NULL)), 0) AS max_requests
            FROM songs s WHERE ({TO_SEARCH} OR {TO_LINK}) AND {DUE}""",  # noqa: S608 - only fixed text
            (now_ms(),),
        ).fetchone()
        return dict(row)

    def _names(self, song: sqlite3.Row) -> tuple[str, str, float | None]:
        """What to look for: the radio's artist, or its alias, and title, and the length."""
        with self.db.connect() as conn:
            artist, title = conn.execute(
                "SELECT artist_raw, title_raw FROM radio_names WHERE song_id = ? ORDER BY id",
                (song["id"],),
            ).fetchone()
            return alias_for(conn, artist) or artist, title, radio_length(conn, song["id"])

    def _look_up_on_deezer(self, song: sqlite3.Row) -> None:
        artist, title, length = self._names(song)
        found = find_track(
            lambda text: self.deezer.search(text, DEEZER_RESULTS),
            deezer_texts(artist, title),
            artist,
            title,
            length,
            thorough=True,
        )
        if found:
            # Search results leave out the guests.
            full = self.deezer.track(found.track.deezer_id)
            self._save(song, found._replace(track=full or found.track), "Deezer")
            return
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE songs SET deezer_checked_at = ? WHERE id = ?", (now_ms(), song["id"])
            )
        log.info("%s - %s: not found on Deezer", song["artist"], song["title"])

    def _look_up_on_spotify(self, song: sqlite3.Row) -> str:
        """Returns the song's ID, which is another one if it was merged."""
        # A song only counts as unmatched after a real answer. Otherwise it stays in the queue.
        found, weak = None, False
        if song["deezer_id"] is None or (song["weak"] and song["match_status"] == "matched"):
            artist, title, length = self._names(song)
            found = find_track(
                self.spotify.search, search_texts(artist, title), artist, title, length
            )
        if found is None and song["isrc"] and (same := self.spotify.find_recording(song["isrc"])):
            # The same track as on Deezer, so a weak match is not confirmed by it.
            found = Match(replace(same, deezer_id=song["deezer_id"]), 1, False)
            weak = bool(song["weak"])
        self.error = None
        self._errors = 0
        if found:
            return self._save(song, found._replace(weak=weak), "Spotify")
        with self.db.transaction() as conn:
            if self._unchanged(conn, song):
                self._not_on_spotify(conn, song)
        log.info("%s - %s: not found on Spotify", song["artist"], song["title"])
        return song["id"]

    def _save(self, song: sqlite3.Row, found: Match, service: str) -> str:
        with self.db.transaction() as conn:
            if not self._unchanged(conn, song):
                return song["id"]
            status = "manual" if song["match_status"] == "manual" else "matched"
            song_id = apply_track(conn, song["id"], found.track, status, found.score, found.weak)
        log.info(
            "%s - %s: %s - %s (%s%s)",
            song["artist"],
            song["title"],
            ", ".join(found.track.artists),
            found.track.title,
            service,
            ", weak" if found.weak else "",
        )
        return song_id

    @staticmethod
    def _unchanged(conn: sqlite3.Connection, song: sqlite3.Row) -> bool:
        """False if the song was linked by hand or merged during the lookup."""
        return bool(
            conn.execute(
                """SELECT 1 FROM songs WHERE id = ? AND match_status = ? AND deezer_id IS ?
                    AND spotify_id IS NULL""",
                (song["id"], song["match_status"], song["deezer_id"]),
            ).fetchone()
        )

    @staticmethod
    def _not_on_spotify(conn: sqlite3.Connection, song: sqlite3.Row, failed: int = 0) -> None:
        """Try again in a month. A song from Deezer stays identified, and weak if it was.

        "failed" is the number of failed lookups, if there was no answer.
        """
        conn.execute(
            """UPDATE songs SET next_lookup_at = ?, failed_lookups = ?, match_status =
                CASE WHEN match_status = 'pending' THEN 'unmatched' ELSE match_status END
            WHERE id = ?""",
            (now_ms() + RETRY_UNMATCHED, failed, song["id"]),
        )

    def _failed(self, song: sqlite3.Row) -> None:
        """Try a song again later, so that the others get their turn."""
        with self.db.transaction() as conn:
            if not self._unchanged(conn, song):
                return
            failed = conn.execute(
                "UPDATE songs SET failed_lookups = failed_lookups + 1 WHERE id = ? "
                "RETURNING failed_lookups",
                (song["id"],),
            ).fetchone()[0]
            # After giving up, there are as many attempts again a month later.
            if attempt := failed % ATTEMPTS:
                conn.execute(
                    "UPDATE songs SET next_lookup_at = ? WHERE id = ?",
                    (now_ms() + RETRY_FAILED[attempt - 1], song["id"]),
                )
            else:
                self._not_on_spotify(conn, song, failed)
