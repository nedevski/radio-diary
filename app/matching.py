"""Choosing the right track for a song on the radio. Nothing here is saved."""

import re
from collections.abc import Callable
from typing import NamedTuple

from app.text import (
    SIMILAR,
    SURE,
    artist_score,
    clean,
    first_artist,
    other_version,
    short_title,
    title_score,
)
from app.tracks import Track

SAME_LENGTH_SECONDS = 15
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
