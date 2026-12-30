"""A track of a music service, and reading it from an answer of that service."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

log = logging.getLogger(__name__)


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


def readable_tracks(items: list, parse: Callable[[dict], Track]) -> list[Track]:
    """The tracks in an answer, without the ones that are not as expected."""
    tracks = []
    for item in items:
        try:
            tracks.append(parse(item))
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            log.warning("Left out an unreadable track (%s: %s)", type(error).__name__, error)
    return tracks
