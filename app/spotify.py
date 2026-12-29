"""The few Spotify calls the app needs. They only read the public catalogue."""

import math
import re
import threading
import time
from dataclasses import dataclass

import httpx

TOKEN_URL = "https://accounts.spotify.com/api/token"  # noqa: S105 - an address, not a secret
API_URL = "https://api.spotify.com/v1"
MARKET = "BG"
SECONDS_BETWEEN_CALLS = 1.0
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
    id: str
    artists: tuple[str, ...]
    title: str
    isrc: str | None = None
    cover_url: str | None = None


def parse_track(data: dict) -> Track:
    images = data.get("album", {}).get("images") or []
    smallest = min(images, key=lambda image: image.get("width") or 0, default={})
    isrc = (data.get("external_ids") or {}).get("isrc") or ""
    return Track(
        id=data["id"],
        artists=tuple(artist["name"] for artist in data["artists"]),
        title=data["name"],
        isrc=isrc.replace("-", "").strip().upper() or None,
        cover_url=smallest.get("url"),
    )


def parse_track_link(link: str) -> str | None:
    """The track ID in a Spotify link."""
    match = TRACK_LINK.fullmatch(link.strip())
    return match[1] if match else None


class SpotifyClient:
    """Makes one call at a time, at most one per second."""

    def __init__(self, client_id: str, client_secret: str, http: httpx.Client | None = None):
        self._login = (client_id, client_secret)
        self.configured = bool(client_id and client_secret)
        self._http = http or httpx.Client(timeout=20)
        self._lock = threading.Lock()
        self._token = ""
        self._token_expires = 0.0
        self._last_call = 0.0
        self._blocked_until = 0.0

    def search(self, text: str) -> list[Track]:
        params = {"q": text, "type": "track", "limit": 10, "market": MARKET}
        data = self._get("/search", params) or {}
        items = data.get("tracks", {}).get("items", [])
        return [parse_track(item) for item in items if item and item.get("artists")]

    def track(self, track_id: str) -> Track | None:
        data = self._get(f"/tracks/{track_id}", {"market": MARKET})
        return parse_track(data) if data else None

    def _get(self, path: str, params: dict) -> dict | None:
        if not self.configured:
            raise KeysRejected("the Spotify keys are not set in .env.")
        with self._lock:
            for attempt in (1, 2):
                headers = {"Authorization": f"Bearer {self._get_token()}"}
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
        blocked = self._blocked_until - time.monotonic()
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
            self._blocked_until = time.monotonic() + seconds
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
