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
ARTIST_SEPARATOR = re.compile(r"\s*(?:[/,&;]|\bx\b|\bft\b\.?|\bfeat\b\.?|\band\b|\bи\b)\s*", re.I)
GUEST_SEPARATOR = re.compile(r"\s*[/,;]\s*|\s+(?:x|ft\.?|feat\.?)\s+", re.I)


def clean(text: str) -> str:
    """Lowercase Latin words without accents or punctuation."""
    latin = unicodedata.normalize("NFC", text).lower().translate(LATIN)
    text = unicodedata.normalize("NFKD", latin)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[\W_]+", " ", text).strip()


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
