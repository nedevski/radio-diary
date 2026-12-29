"""The few Spotify calls the app needs. They only read the public catalogue."""

import logging
import math
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.db import Database

log = logging.getLogger(__name__)

TOKEN_URL = "https://accounts.spotify.com/api/token"  # noqa: S105 - an address, not a secret
API_URL = "https://api.spotify.com/v1"
MARKET = "BG"
SECONDS_BETWEEN_CALLS = 1.0
HOUR = 3600 * 1000
TRACK_LINK = re.compile(
    r"(?:https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(?:embed/)?track/|spotify:track:)?"
    r"([A-Za-z0-9]{22})(?:[/?#].*)?"
)


class SpotifyError(Exception):
    """Spotify cannot be used right now. The song should be tried again later."""


class KeysRejected(SpotifyError):
    """The client ID or secret does not work."""


class RateLimited(SpotifyError):
    def __init__(self, seconds: int):
        super().__init__(f"Spotify asked to wait {seconds} seconds")
        self.seconds = seconds


@dataclass(frozen=True)
class Track:
    """A song on Spotify, or on Deezer if it has no Spotify ID."""

    id: str | None
    artists: tuple[str, ...]
    title: str
    isrc: str | None = None
    cover_url: str | None = None
    album: str | None = None
    year: int | None = None
    duration_s: int | None = None
    deezer_id: int | None = None

    def __post_init__(self) -> None:
        if not self.title or not self.artists or not all(self.artists):
            raise ValueError("a track without a title or artist")


def clean_isrc(isrc: str | None) -> str | None:
    return (isrc or "").replace("-", "").strip().upper() or None


def release_year(date: str | None) -> int | None:
    """The year of "2003-03-25" or "2003". Unknown dates are "0000-00-00"."""
    year = (date or "")[:4]
    return int(year) if year.isdecimal() and int(year) else None


def parse_track(data: dict) -> Track:
    album = data.get("album") or {}
    images = album.get("images") or []
    smallest = min(images, key=lambda image: image.get("width") or 0, default={})
    return Track(
        id=data["id"],
        artists=tuple(artist["name"] for artist in data["artists"]),
        title=data["name"],
        isrc=clean_isrc((data.get("external_ids") or {}).get("isrc")),
        cover_url=smallest.get("url"),
        album=album.get("name"),
        year=release_year(album.get("release_date")),
        duration_s=round(data["duration_ms"] / 1000) if data.get("duration_ms") else None,
    )


def readable_tracks(items: list, parse: Callable[[dict], Track]) -> list[Track]:
    """The tracks in an answer, without the ones that are not as expected."""
    tracks = []
    for item in items:
        try:
            tracks.append(parse(item))
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            log.warning("Left out an unreadable track (%s: %s)", type(error).__name__, error)
    return tracks


def parse_track_link(link: str) -> str | None:
    """The track ID in a Spotify link."""
    match = TRACK_LINK.fullmatch(link.strip())
    return match[1] if match else None


def requests_last_day(conn: sqlite3.Connection) -> int:
    since = int(time.time() * 1000) - 24 * HOUR
    return conn.execute(
        "SELECT coalesce(sum(requests), 0) FROM spotify_usage WHERE hour > ?", (since,)
    ).fetchone()[0]


def refusal_reason(response: httpx.Response) -> str | None:
    """Why Spotify refused more requests. Without a reason, they only came too fast."""
    try:
        reason = response.json()["error"]["reason"]
    except ValueError, KeyError, TypeError:
        return None
    return str(reason)[:100] if reason else None


class SpotifyClient:
    """Makes one call at a time, at most one per second.

    With a database, it also counts its requests, and remembers after a restart how long
    Spotify asked to wait.
    """

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        http: httpx.Client | None = None,
        db: Database | None = None,
    ):
        self._login = (client_id, client_secret)
        self.configured = bool(client_id and client_secret)
        self._http = http or httpx.Client(timeout=20)
        self._lock = threading.Lock()
        self._token = ""
        self._token_expires = 0.0
        self._last_call = 0.0
        self._db = db
        self._blocked_until = self._load_wait()

    @property
    def blocked_until(self) -> int | None:
        """The end of the wait that Spotify asked for, in milliseconds."""
        return int(self._blocked_until * 1000) if self._blocked_until > time.time() else None

    def _load_wait(self) -> float:
        if self._db is None:
            return 0.0
        with self._db.connect() as conn:
            ends = conn.execute(
                "SELECT max(ends_at) FROM spotify_blocks WHERE client_id = ?", (self._login[0],)
            ).fetchone()[0]
        return (ends or 0) / 1000

    def _wait(self, seconds: int, reason: str | None) -> None:
        now = time.time()
        self._blocked_until = now + seconds
        if self._db is None:
            return
        with self._db.connect() as conn:
            conn.execute(
                """INSERT INTO spotify_blocks (client_id, started_at, ends_at, reason, requests)
                VALUES (?, ?, ?, ?, ?)""",
                (
                    self._login[0],
                    int(now * 1000),
                    math.ceil(self._blocked_until * 1000),
                    reason,
                    requests_last_day(conn),
                ),
            )

    def _count_request(self) -> None:
        if self._db is None:
            return
        with self._db.connect() as conn:
            conn.execute(
                """INSERT INTO spotify_usage (hour, requests) VALUES (?, 1)
                ON CONFLICT DO UPDATE SET requests = requests + 1""",
                (int(time.time()) // 3600 * HOUR,),
            )

    def search(self, text: str) -> list[Track]:
        params = {"q": text, "type": "track", "limit": 10, "market": MARKET}
        data = self._get("/search", params) or {}
        return readable_tracks((data.get("tracks") or {}).get("items") or [], parse_track)

    def track(self, track_id: str) -> Track | None:
        data = self._get(f"/tracks/{track_id}", {"market": MARKET})
        return next(iter(readable_tracks([data] if data else [], parse_track)), None)

    def _get(self, path: str, params: dict) -> dict | None:
        if not self.configured:
            raise KeysRejected("the Spotify keys are not set in .env.")
        with self._lock:
            for attempt in (1, 2):
                headers = {"Authorization": f"Bearer {self._get_token()}"}
                self._count_request()
                response = self._call("GET", f"{API_URL}{path}", params=params, headers=headers)
                if response.status_code == 401 and attempt == 1:
                    self._token = ""  # it may have expired early
                    continue
                break
        if response.status_code in (400, 404):
            return None
        if response.status_code in (401, 403):
            raise KeysRejected(
                "Spotify refused access. The Spotify app's owner needs an active Premium account."
            )
        return self._json(response)

    def _get_token(self) -> str:
        if not self._token or time.monotonic() > self._token_expires:
            response = self._call(
                "POST", TOKEN_URL, data={"grant_type": "client_credentials"}, auth=self._login
            )
            if response.status_code in (400, 401, 403):
                raise KeysRejected(
                    "Spotify rejected the keys. Check SPOTIFY_CLIENT_ID and "
                    "SPOTIFY_CLIENT_SECRET in .env."
                )
            data = self._json(response)
            self._token = data["access_token"]
            self._token_expires = time.monotonic() + data.get("expires_in", 3600) - 60
        return self._token

    def _call(self, method: str, url: str, **options) -> httpx.Response:
        # A lookup by hand must not call either while Spotify asked to wait.
        blocked = self._blocked_until - time.time()
        if blocked > 0:
            raise RateLimited(math.ceil(blocked))
        time.sleep(max(0.0, self._last_call + SECONDS_BETWEEN_CALLS - time.monotonic()))
        try:
            response = self._http.request(method, url, **options)
        except httpx.HTTPError as error:
            raise SpotifyError(f"Spotify cannot be reached ({type(error).__name__})") from error
        finally:
            self._last_call = time.monotonic()
        if response.status_code == 429:
            wait = response.headers.get("retry-after", "")
            seconds = max(1, int(wait)) if wait.isdecimal() else 60
            self._wait(seconds, refusal_reason(response))
            raise RateLimited(seconds)
        if response.status_code >= 500:
            raise SpotifyError(f"Spotify answered with error {response.status_code}")
        return response

    @staticmethod
    def _json(response: httpx.Response) -> dict:
        try:
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, ValueError) as error:
            raise SpotifyError(f"unexpected answer ({response.status_code})") from error
