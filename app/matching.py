"""Finding songs on Spotify or Deezer and merging different spellings of the same song."""

import logging
import re
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import replace
from math import inf
from statistics import median
from typing import NamedTuple

from app.db import Database
from app.deezer import DeezerClient, DeezerError
from app.names import create_song
from app.queries import STATE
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
    other_version,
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
RETRY_ERROR_SECONDS = 60
ERRORS_IN_A_ROW = 3  # then Spotify is down, and is left alone for as long as after wrong keys
# Songs are looked up on Deezer if Spotify cannot be used for longer than this.
SHORT_WAIT_SECONDS = 5 * 60
DEEZER_SECONDS = 1  # between two songs
DEEZER_RESULTS = 25
# How much shorter or longer than on the radio a track usually is at most, in seconds
SHORTER, LONGER = 15, 60
DOUBT = 0.05  # how much similarity a sign of another version costs


class Match(NamedTuple):
    track: Track
    score: float
    weak: bool  # the right song, but maybe another version of it


def search_texts(artist: str, title: str) -> list[str]:
    """What to search for: the radio's spelling, then the main artist in Latin letters."""
    spelled = re.sub(r'[/,&()"]|\b(?:ft|feat)\b\.?', " ", f"{artist} {title}", flags=re.I)
    spelled = re.sub(r"\s+", " ", spelled).strip()
    latin = f"{clean(first_artist(artist))} {clean(short_title(title))}".strip()
    return [spelled, latin] if latin and latin != spelled.lower() else [spelled]


def deezer_texts(artist: str, title: str) -> list[str]:
    """Deezer also has Bulgarian songs with the artist in Latin and the title in Cyrillic."""
    mixed = f"{clean(first_artist(artist))} {short_title(title).rstrip('.').lower()}".strip()
    return list(dict.fromkeys([*search_texts(artist, title), mixed]))


def best_track(
    artist: str, title: str, tracks: list[Track], length: float | None = None
) -> Match | None:
    """The track with the most similar artist and title. Of equal ones, the first.

    If it is only fairly similar, its length also has to be about the one on the radio.
    The usual version of a song is better than a live one or a remix.
    """
    found = []
    for track in tracks:
        score = min(artist_score(artist, track.artists), title_score(title, track.title))
        if score >= SURE or (score >= SIMILAR and _same_length(track, length)):
            doubts = other_version(title, track.title, track.album) + _odd_length(track, length)
            found.append((doubts, Match(track, score, doubts > 0 or score < SURE)))
    best = max(found, key=lambda entry: entry[1].score - DOUBT * entry[0], default=None)
    return best[1] if best else None


def _same_length(track: Track, length: float | None) -> bool:
    if track.duration_s is None or length is None:
        return False
    return abs(track.duration_s - length) <= SAME_LENGTH_SECONDS


def _odd_length(track: Track, length: float | None) -> bool:
    if track.duration_s is None or length is None:
        return False
    return not -SHORTER <= track.duration_s - length <= LONGER


def find_track(
    search: Callable[[str], list[Track]],
    texts: list[str],
    artist: str,
    title: str,
    length: float | None = None,
    thorough: bool = False,
) -> Match | None:
    """Search until a track is similar enough or, if thorough, until it is not weak either."""
    tracks = []
    found = None
    for text in texts:
        tracks += search(text)
        found = best_track(artist, title, tracks, length)
        if found and found.score >= SURE and not (thorough and found.weak):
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
    conn: sqlite3.Connection,
    song_id: str,
    track: Track,
    status: str,
    score: float | None = None,
    weak: bool = False,
) -> str:
    """Save a match. If another song already is this track, merge into it and return its ID."""
    artist, title = track.artists[0], title_key(track.title)
    existing = conn.execute(
        """SELECT id, weak FROM songs WHERE id != :id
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
        song_id = existing["id"]
    # A better match replaces a weak one. Otherwise the existing song only gets what it lacks.
    if existing and (weak or not existing["weak"]):
        # The existing song may only have been known on the other service.
        conn.execute(
            """UPDATE songs SET isrc = coalesce(isrc, ?), spotify_id = coalesce(spotify_id, ?),
                deezer_id = coalesce(deezer_id, ?), cover_url = coalesce(cover_url, ?),
                match_status = CASE WHEN ? = 'manual' THEN 'manual' ELSE match_status END
            WHERE id = ?""",
            (track.isrc, track.id, track.deezer_id, track.cover_url, status, song_id),
        )
        return song_id
    conn.execute(
        """UPDATE songs SET artist = ?, title = ?, main_artist = ?, artist_key = ?, title_key = ?,
            isrc = ?, spotify_id = ?, deezer_id = ?, cover_url = ?, match_status = ?,
            match_score = ?, weak = ?, next_lookup_at = NULL, failed_lookups = 0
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
            weak,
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
        """SELECT n.id, n.song_id, n.artist_raw, n.title_raw, s.weak,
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
        """UPDATE songs SET match_status = 'pending', next_lookup_at = NULL, failed_lookups = 0,
            deezer_checked_at = NULL WHERE id = ?""",
        again,
    )
    return len(again)


# Identified on Deezer, but without the Spotify ID that is needed to play it
WITHOUT_LINK = "s.deezer_id IS NOT NULL AND s.spotify_id IS NULL"
WEAK = f"{WITHOUT_LINK} AND s.weak AND s.match_status = 'matched'"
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
                    f"""{SONG} WHERE s.id = ? AND {WITHOUT_LINK} AND s.isrc IS NOT NULL
                        AND coalesce(s.next_lookup_at, 0) <= ?""",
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
                AND coalesce(s.next_lookup_at, 0) <= ? ORDER BY s.id LIMIT 1""",
            (now_ms(),),
        ).fetchone()

    @staticmethod
    def _next_for_spotify(conn: sqlite3.Connection) -> sqlite3.Row | None:
        """Songs without a match first, then weak ones, then those that only lack the link."""
        now = now_ms()
        return (
            conn.execute(
                f"""{SONG} WHERE (s.match_status IN ('pending', 'unmatched') OR ({WEAK}))
                    AND coalesce(s.next_lookup_at, 0) <= ?
                ORDER BY s.match_status = 'pending' DESC, s.match_status = 'unmatched' DESC, s.id
                LIMIT 1""",
                (now,),
            ).fetchone()
            or conn.execute(
                f"""{SONG} WHERE {WITHOUT_LINK} AND s.isrc IS NOT NULL
                    AND coalesce(s.next_lookup_at, 0) <= ?
                ORDER BY (SELECT count(*) FROM radio_names n JOIN plays p ON p.radio_name_id = n.id
                    WHERE n.song_id = s.id) DESC, s.id
                LIMIT 1""",  # noqa: S608 - only fixed text
                (now,),
            ).fetchone()
        )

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
        if found is None and song["isrc"]:
            same = next(
                (
                    track
                    for track in self.spotify.search(f"isrc:{song['isrc']}")
                    if track.isrc == song["isrc"]
                ),
                None,
            )
            if same:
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
    def _not_on_spotify(conn: sqlite3.Connection, song: sqlite3.Row) -> None:
        """Try again in a month. A song from Deezer stays identified, and weak if it was."""
        conn.execute(
            """UPDATE songs SET next_lookup_at = ?, failed_lookups = 0, match_status =
                CASE WHEN match_status = 'pending' THEN 'unmatched' ELSE match_status END
            WHERE id = ?""",
            (now_ms() + RETRY_UNMATCHED, song["id"]),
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
            if failed <= len(RETRY_FAILED):
                conn.execute(
                    "UPDATE songs SET next_lookup_at = ? WHERE id = ?",
                    (now_ms() + RETRY_FAILED[failed - 1], song["id"]),
                )
            else:
                self._not_on_spotify(conn, song)


def waiting_songs(conn: sqlite3.Connection) -> dict[str, int]:
    """How many songs wait for each step of the lookups on Spotify, or cannot be found there."""
    row = conn.execute(
        f"""SELECT count(*) FILTER (WHERE s.match_status = 'pending') AS pending,
            count(*) FILTER (WHERE s.match_status = 'pending' AND s.deezer_checked_at IS NOT NULL)
                AS not_on_deezer,
            count(*) FILTER (WHERE {STATE} = 'weak') AS weak,
            count(*) FILTER (WHERE {STATE} = 'no_link') AS without_link,
            count(*) FILTER (WHERE {STATE} = 'not_on_spotify') AS not_on_spotify
        FROM songs s"""  # noqa: S608 - only fixed text
    ).fetchone()
    return dict(row)
