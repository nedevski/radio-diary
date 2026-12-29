"""Reading a station's now-playing feed."""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

FEED_URL = "https://np.tritondigital.com/public/nowplaying"
MAX_ENTRIES = 50  # the feed never returns more


class FeedError(Exception):
    """The feed could not be read."""


@dataclass(frozen=True)
class Entry:
    started_at: int  # UTC, milliseconds
    artist: str
    title: str
    duration: float | None = None
    radio_id: str | None = None


def parse(content: bytes) -> list[Entry]:
    """Read the entries, oldest first. Entries without an artist, title or time are ignored."""
    try:
        root = ET.fromstring(content)  # noqa: S314 - Python's parser limits entity expansion
    except ET.ParseError as error:
        raise FeedError("the feed did not return valid XML") from error
    if root.tag != "nowplaying-info-list":
        raise FeedError("the feed returned something other than a song list")

    entries = []
    for item in root.iter("nowplaying-info"):
        values = {
            prop.get("name"): re.sub(r"\s+", " ", prop.text or "").strip()
            for prop in item.iter("property")
        }
        artist, title = values.get("track_artist_name"), values.get("cue_title")
        start = values.get("cue_time_start") or f"{item.get('timestamp', '')}000"
        if not artist or not title or not start.isdecimal() or int(start) == 0:
            continue
        entries.append(
            Entry(
                started_at=int(start),
                artist=artist,
                title=title,
                duration=_seconds(values.get("cue_time_duration")),
                radio_id=values.get("program_id") or None,
            )
        )
    return sorted(entries, key=lambda entry: entry.started_at)


def _seconds(value: str | None) -> float | None:
    try:
        seconds = float(value or "")
    except ValueError:
        return None
    return seconds if 0 < seconds < 24 * 3600 else None


def fetch(mount: str) -> list[Entry]:
    params = {"mountName": mount, "numberToFetch": MAX_ENTRIES, "eventType": "track"}
    try:
        response = httpx.get(FEED_URL, params=params, timeout=20, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise FeedError(f"the feed answered with error {error.response.status_code}") from error
    except httpx.HTTPError as error:
        raise FeedError(f"the feed could not be reached ({type(error).__name__})") from error
    entries = parse(response.content)
    if not entries:
        raise FeedError(f"the feed has no songs for {mount}")
    return entries
