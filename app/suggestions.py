"""Songs to choose from when matching by hand, from Spotify and Deezer."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import chain, zip_longest

from app.deezer import DeezerClient, DeezerError
from app.matching import search_texts
from app.spotify import KeysRejected, SpotifyClient, SpotifyError, Track, parse_track_link
from app.text import artist_score, title_score

SUGGESTIONS = 10


def suggest(
    spotify: SpotifyClient, deezer: DeezerClient, artist: str, title: str, text: str = ""
) -> tuple[list[Track], list[str]]:
    """The best tracks, and what went wrong. A text replaces the search for the radio's name."""
    if "spotify" in text and (track_id := parse_track_link(text)):
        tracks, problems = _try(lambda: [spotify.track(track_id)])
        return [track for track in tracks if track], problems

    texts = [text] if text else search_texts(artist, title)
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda service: _search(service, texts), (spotify, deezer)))
    # Alternating keeps the best results of both services at the top.
    mixed = chain.from_iterable(zip_longest(*(tracks for tracks, _ in answers)))
    tracks = _without_repeats([track for track in mixed if track])
    if not text:
        tracks.sort(
            key=lambda track: artist_score(artist, track.artists) + title_score(title, track.title),
            reverse=True,
        )
    return tracks[:SUGGESTIONS], [problem for _, problems in answers for problem in problems]


def _search(service: SpotifyClient | DeezerClient, texts: list[str]) -> tuple[list, list[str]]:
    found, problems = [], []
    for text in texts:
        tracks, problems = _try(lambda text=text: service.search(text))
        found += tracks
        if problems:
            break
    return found, problems


def _try(call: Callable[[], list]) -> tuple[list, list[str]]:
    try:
        return call(), []
    except (SpotifyError, DeezerError) as error:
        problem = str(error)
        return [], [problem[:1].upper() + problem[1:]]


def _without_repeats(tracks: list[Track]) -> list[Track]:
    """One entry per recording, with the Spotify version if there is one."""
    kept: dict[object, Track] = {}
    for track in tracks:
        key = track.isrc or track.id or track.deezer_id
        if key not in kept or (track.id and not kept[key].id):
            kept[key] = track
    return list(kept.values())


def prefer_spotify(spotify: SpotifyClient, track: Track) -> Track:
    """The same recording on Spotify, so it can be played. Otherwise the Deezer track itself.

    Raises SpotifyError if Spotify cannot answer now. Without working keys it never will.
    """
    if track.isrc is None:
        return track
    try:
        found = spotify.search(f"isrc:{track.isrc}")
    except KeysRejected:
        return track
    same = next((other for other in found if other.isrc == track.isrc), None)
    return replace(same, deezer_id=track.deezer_id) if same else track
