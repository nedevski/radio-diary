"""Searching artists and songs by the start of their words, in Cyrillic or Latin letters.

A name matches with the radio's spelling and with that of Spotify or Deezer. All names are compared
in Python, which takes well under a second for tens of thousands of them.
"""

import json
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterable
from functools import cache
from itertools import islice
from typing import NamedTuple

from app.queries import one_song
from app.text import clean, loose, main_artist

SONGS = 6
ARTISTS = 2
JOINED = 6  # words that may be written as one, as in "B.T.R." and "AC/DC"
EXACT, LOOSE = 0, 1  # how well a name matches; the best comes first

NAMES = """SELECT n.id, n.song_id, n.artist_raw, n.title_raw, s.artist, s.title, s.main_artist,
    s.artist_key FROM radio_names n JOIN songs s ON s.id = n.song_id"""


class Words(NamedTuple):
    single: tuple[str, ...]
    joined: frozenset[str]


def _words(cleaned: str) -> Words:
    single = tuple(cleaned.split())
    joined = {
        "".join(single[start:end])
        for start in range(len(single))
        for end in range(start + 2, min(start + JOINED, len(single)) + 1)
    }
    return Words(single, frozenset(joined))


@cache  # only for names in the database, never for what is typed
def _name_words(text: str) -> tuple[Words, Words]:
    cleaned = clean(text)
    return _words(cleaned), _words(loose(cleaned))


@cache
def _radio_main_artist(artist: str) -> str:
    return main_artist(artist)


def _found(wanted: list[str], names: list[Words]) -> bool:
    """Whether each word starts a word of the names, or all of them together do."""

    def has(word: str) -> bool:
        return any(
            word in name.joined or any(other.startswith(word) for other in name.single)
            for name in names
        )

    return all(map(has, wanted)) or (len(wanted) > 1 and has("".join(wanted)))


def matcher(text: str) -> Callable[[Iterable[str]], int | None]:
    """A function that says how well names match the text: EXACT, LOOSE or None."""
    cleaned = clean(text)
    wanted = cleaned.split(), loose(cleaned).split()

    def match(names: Iterable[str]) -> int | None:
        if not cleaned:
            return None
        words = [_name_words(name) for name in names]
        for level in (EXACT, LOOSE):
            if _found(wanted[level], [name[level] for name in words]):
                return level
        return None

    return match


def _song_names(row: sqlite3.Row) -> tuple[str, ...]:
    return row["artist_raw"], row["title_raw"], row["artist"], row["title"]


def radio_names(conn: sqlite3.Connection, text: str) -> list[int]:
    """The IDs of the radio names of all songs that match."""
    match = matcher(text)
    rows = conn.execute(NAMES).fetchall()
    songs = {row["song_id"] for row in rows if match(_song_names(row)) is not None}
    return [row["id"] for row in rows if row["song_id"] in songs]


def suggestions(conn: sqlite3.Connection, text: str) -> dict:
    """The best matching artists and songs. The most played come first."""
    match = matcher(text)
    levels: dict[str, int] = {}  # by song
    artist_levels: dict[str, int] = {}  # by artist key
    names, artist_songs = defaultdict(list), defaultdict(set)
    spelling = {}
    for row in conn.execute(NAMES):
        song_id, key = row["song_id"], row["artist_key"]
        names[song_id].append(row["id"])
        artist_songs[key].add(song_id)
        spelling[song_id] = row["main_artist"]
        level = match(_song_names(row))
        if level is None:
            continue
        levels[song_id] = min(level, levels.get(song_id, level))
        level = match([row["main_artist"], _radio_main_artist(row["artist_raw"])])
        if level is not None:
            artist_levels[key] = min(level, artist_levels.get(key, level))

    needed = set(levels).union(*(artist_songs[key] for key in artist_levels))
    plays = _count_plays(conn, {song_id: names[song_id] for song_id in needed})
    found_songs = sorted(levels, key=lambda song_id: (levels[song_id], -plays[song_id], song_id))
    artists = sorted(
        artist_levels,
        key=lambda key: (artist_levels[key], -sum(plays[s] for s in artist_songs[key]), key),
    )
    return {
        "artists": [
            {"key": key, "name": spelling[max(artist_songs[key], key=lambda s: plays[s])]}
            for key in islice(
                (
                    key
                    for key in artists
                    if _listed(conn, [name for s in artist_songs[key] for name in names[s]])
                ),
                ARTISTS,
            )
        ],
        "songs": [
            one_song(conn, song_id)
            for song_id in islice((s for s in found_songs if _listed(conn, names[s])), SONGS)
        ],
    }


def _count_plays(conn: sqlite3.Connection, names: dict[str, list[int]]) -> dict[str, int]:
    """Plays by song. Those of deleted stations count too, as leaving them out is much slower."""
    ids = json.dumps([name for song_names in names.values() for name in song_names])
    counts = dict(
        conn.execute(
            """SELECT radio_name_id, count(*) FROM plays
            WHERE radio_name_id IN (SELECT value FROM json_each(?)) GROUP BY radio_name_id""",
            (ids,),
        ).fetchall()
    )
    return {s: sum(counts.get(name, 0) for name in song_names) for s, song_names in names.items()}


def _listed(conn: sqlite3.Connection, names: list[int]) -> bool:
    """Whether the song list has any of the names. It leaves out deleted stations."""
    return bool(
        conn.execute(
            """SELECT EXISTS (SELECT 1 FROM plays p JOIN stations st ON st.id = p.station_id
            WHERE st.deleted_at IS NULL
                AND p.radio_name_id IN (SELECT value FROM json_each(?)))""",
            (json.dumps(names),),
        ).fetchone()[0]
    )
