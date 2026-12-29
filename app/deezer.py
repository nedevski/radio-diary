"""The two Deezer calls, for matching by hand and while Spotify cannot be used. No key needed."""

import httpx

from app.db import Database
from app.spotify import Track, clean_isrc, readable_tracks, release_year
from app.usage import DEEZER, count_request

API_URL = "https://api.deezer.com"
NO_DATA = 800
QUOTA = 4


class DeezerError(Exception):
    """Deezer cannot be used right now."""


def parse_track(data: dict) -> Track:
    album = data.get("album") or {}
    # Search results only have the main artist, a single track has them all.
    artists = [data["artist"]["name"], *(a["name"] for a in data.get("contributors") or [])]
    return Track(
        id=None,
        artists=tuple(dict.fromkeys(artists)),
        title=data["title"],
        isrc=clean_isrc(data.get("isrc")),
        cover_url=album.get("cover_medium"),
        album=album.get("title"),
        year=release_year(data.get("release_date")),
        duration_s=data.get("duration"),
        deezer_id=data["id"],
    )


class DeezerClient:
    def __init__(self, http: httpx.Client | None = None, db: Database | None = None):
        self._http = http or httpx.Client(timeout=20)
        self._db = db

    def search(self, text: str, limit: int = 10) -> list[Track]:
        data = self._get("/search", {"q": text, "limit": limit}) or {}
        return readable_tracks(data.get("data") or [], parse_track)

    def track(self, track_id: int) -> Track | None:
        data = self._get(f"/track/{track_id}", {})
        return next(iter(readable_tracks([data] if data else [], parse_track)), None)

    def _get(self, path: str, params: dict) -> dict | None:
        if self._db:
            count_request(self._db, DEEZER)
        try:
            response = self._http.get(f"{API_URL}{path}", params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as error:
            raise DeezerError(f"Deezer answered with error {error.response.status_code}") from error
        except httpx.HTTPError as error:
            raise DeezerError(f"Deezer cannot be reached ({type(error).__name__})") from error
        except ValueError as error:
            raise DeezerError("Deezer gave an unexpected answer") from error
        # Errors also come with status 200.
        if error := data.get("error"):
            if error.get("code") == NO_DATA:
                return None
            if error.get("code") == QUOTA:
                raise DeezerError("Deezer asked to wait a few seconds")
            raise DeezerError(f"Deezer answered with an error: {error.get('message')}")
        return data
