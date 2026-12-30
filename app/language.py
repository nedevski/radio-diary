"""The language of the pages. The English texts in the code are also the keys of the dictionary."""

import json
import re
from functools import cache
from pathlib import Path

from fastapi import Request

# The first one is the default, whatever language the browser prefers.
LANGUAGES = ("bg", "en")
DEFAULT = LANGUAGES[0]
OTHER = {"bg": "en", "en": "bg"}
COOKIE = "lang"
COOKIE_SECONDS = 365 * 24 * 60 * 60
DICTIONARY = Path(__file__).parent / "static/lang/bg.json"


@cache
def dictionary() -> dict[str, dict]:
    """The parts "texts", "plurals" and "server". The pages load the same file."""
    return json.loads(DICTIONARY.read_text(encoding="utf-8"))


def chosen(request: Request) -> str | None:
    """The language in an address like "plays?lang=en", which the button in the header opens."""
    wanted = request.query_params.get(COOKIE)
    return wanted if wanted in LANGUAGES else None


def language(request: Request) -> str:
    saved = request.cookies.get(COOKIE)
    return saved if saved in LANGUAGES else DEFAULT


def translate(text: str, lang: str, part: str = "texts") -> str:
    return text if lang == "en" else dictionary()[part].get(text, text)


def translate_marked(html: str, lang: str) -> str:
    """Translate what is between [[ and ]] in a template."""
    return re.sub(
        r"\[\[(.+?)\]\]",
        lambda found: translate(" ".join(found[1].split()), lang),
        html,
        flags=re.DOTALL,
    )
