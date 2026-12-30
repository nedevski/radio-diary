"""Cleaning and comparing artist and song names.

Radio stations and Spotify write the same song differently: "РОБИ" and "Robi", "AC / DC" and
"AC/DC", "Hysteria" and "Hysteria - 2013 Re-Recorded Version". Keys remove those differences.
"""

import re
import unicodedata
from collections.abc import Iterable
from difflib import SequenceMatcher

SIMILAR = 0.85
SURE = 0.90  # below this, songs also need about the same length

LATIN = str.maketrans(
    dict(zip("абвгдезийклмнопрстуфхъьыэ", "abvgdeziyklmnoprstufhayye", strict=True))
    | {"ж": "zh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ю": "yu", "я": "ya"}
    | {"&": " and ", "№": "", "'": "", "’": ""}
)
# In this order. Letters only disappear inside a word, so that "ya" does not find
# every "a", and "zz" not every "z".
LOOSE = [
    (re.compile(pattern), letters)
    for pattern, letters in (
        ("sh", "6"),
        ("ch", "4"),
        ("zh", "j"),
        ("t[sz]", "c"),
        ("ph", "f"),
        ("w", "v"),
        ("ck", "k"),
        ("(?<=[a-z0-9])[yi]+(?=[au])", ""),
        ("y", "i"),
        (r"(?<=[a-z0-9])([a-z])\1+", r"\1"),
    )
]
# Leaves the spaces around it, because matching them here is slow for a text with many
ARTIST_SEPARATOR = re.compile(r"[/,&;]|\bx\b|\bft\b\.?|\bfeat\b\.?|\band\b|\bи\b", re.I)
GUEST_SEPARATOR = re.compile(r"\s*[/,;]\s*|\s+(?:x|ft\.?|feat\.?)\s+", re.I)

# Text in brackets or after " - " names another version if it has one of these words
VERSION_WORD = re.compile(
    "live|remix|remixed|remixes|mix|dub|sped|slowed|recorded|recording|rerecorded|karaoke|"
    "instrumental|acoustic|unplugged|extended|club|demo|tribute|edit|session|version"
)
# and any word besides these, which only describe the usual recording.
USUAL_WORD = re.compile(
    "radio|original|single|album|us|uk|edit|mix|version|remaster|remastered|the|inch|[0-9]+"
)
ALBUM_WORDS = {"live", "unplugged", "karaoke", "tribute"}


def clean(text: str) -> str:
    """Lowercase Latin words without accents or punctuation."""
    latin = unicodedata.normalize("NFC", text).lower().translate(LATIN)
    text = unicodedata.normalize("NFKD", latin)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[\W_]+", " ", text).strip()


def loose(cleaned: str) -> str:
    """Cleaned text without the differences between ways to write Bulgarian in Latin letters.

    "Shturtsite", "Shturcite" and "6turcite" become the same. Only for searching: different
    songs may become the same too.
    """
    for pattern, letters in LOOSE:
        cleaned = pattern.sub(letters, cleaned)
    return cleaned


def _key(text: str) -> str:
    # Names made only of symbols, such as "!!!", are kept as they are.
    return clean(text).replace(" ", "") or text.strip().lower()


def short_title(title: str) -> str:
    """The title without bracketed text and " - Remastered" endings."""
    short = re.sub(r"\s+-\s.*", "", re.sub(r"[(\[/].*", "", title)).strip()
    return short if clean(short) else title.strip()


def _without_the(name: str) -> str:
    return re.sub(r"^the\s+(?=\S)", "", name.strip(), flags=re.I)


def title_key(title: str) -> str:
    return _key(_without_the(short_title(title)))


def artist_key(artist: str) -> str:
    return _key(artist)


def match_key(artist: str, title: str) -> str:
    return f"{artist_key(artist)}|{title_key(title)}"


def artist_keys(artist: str) -> set[str]:
    """The full name and each artist in it, without "The", for comparing."""
    parts = [artist, *ARTIST_SEPARATOR.split(artist)]
    return {_key(_without_the(part)) for part in parts if clean(part)} or {_key(artist)}


def first_artist(artist: str) -> str:
    """The first name, for searching: "INNA & SEAN PAUL" gives "INNA"."""
    return _first(ARTIST_SEPARATOR, artist)


def main_artist(artist: str) -> str:
    """The artist without guests. Keeps "&" and "И", which are often part of a band's name."""
    return _first(GUEST_SEPARATOR, artist)


def _first(separator: re.Pattern, artist: str) -> str:
    first = separator.split(artist.strip())[0].strip()
    # Too short to be a real split, as in "AC / DC"
    return first if len(clean(first)) > 2 else artist.strip()


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def artist_score(artist: str, others: Iterable[str]) -> float:
    """How well the best matching pair of artists agrees, from 0 to 1."""
    mine = artist_keys(artist)
    theirs = {key for other in others for key in artist_keys(other)}
    return max((similarity(a, b) for a in mine for b in theirs), default=0.0)


def title_score(title: str, other: str) -> float:
    return similarity(title_key(title), title_key(other))


def other_version(title: str, track_title: str, album: str | None = None) -> bool:
    """Whether a track is live, a remix or the like, while the radio's title does not say so."""
    wanted = set(clean(title).split())
    for match in re.finditer(r"[(\[]([^)\]]*)|\s-\s(.*)", track_title):
        words = set(clean(match[1] or match[2] or "").split())
        if any(map(VERSION_WORD.fullmatch, words)) and not all(
            map(USUAL_WORD.fullmatch, words - wanted)
        ):
            return True
    return bool(set(clean(album or "").split()) & ALBUM_WORDS - wanted)
