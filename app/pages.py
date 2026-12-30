"""The HTML around every page: the header with its links, the scripts and the footer."""

import os
from contextlib import suppress
from datetime import datetime
from functools import cache
from pathlib import Path
from string import Template
from urllib.parse import quote

from app.language import COOKIE, DEFAULT, OTHER, translate, translate_marked

# Set in the image by the pipeline. See Dockerfile.
VERSION = os.environ.get("BUILD_VERSION", "")
BUILD_DATE = os.environ.get("BUILD_DATE", "")

HERE = Path(__file__).parent
# Address, icon and name of the pages in the header
NAVIGATION = (
    ("./", "radio", "Now playing"),
    ("plays", "history", "History"),
    ("stats", "chart", "Stats"),
)
# In the previews of shared links, which are always in the default language, as other sites do not
# know what the visitor chose. They need the whole address, so it needs the domain name.
PREVIEW_IMAGE = Template(
    '<meta property="og:image" content="https://$domain/static/social.png" />'
    '<meta property="og:image:width" content="1280" />'
    '<meta property="og:image:height" content="640" />'
    '<meta property="og:image:alt" content="$name: $slogan" />'
    '<meta name="twitter:card" content="summary_large_image" />'
)
SLOGAN = "What’s Bulgaria listening to?"
DESCRIPTION = "See what Bulgarian radio stations play, when and how often."
NAME = "Radio Diary"
# The flag, short name and full name on the button that changes the language
LANGUAGE_NAMES = {"bg": ("bg", "БГ", "Български"), "en": ("us", "EN", "English")}
# The pages with texts need them first
DICTIONARY = '<link rel="preload" href="static/lang/bg.json" as="fetch" crossorigin="anonymous" />'
# Counts visitors with Umami. It leaves out what is after the ? in an address, because the pages
# change that for every filter, and it can have the text of a search.
TRACKER = Template(
    '<script defer src="$url" data-website-id="$website" data-exclude-search="true"></script>'
)
# Used by all pages. The browser loads them at once, instead of finding them one after the other.
SHARED_SCRIPTS = ("api", "dom", "format", "i18n", "layout", "songs", "status")


def root(path: str) -> str:
    """The way back to the home page. All links are relative to it, however deep the address is."""
    return "../" * min(path.count("/") - 1, 20) or "./"


@cache
def template(name: str, lang: str) -> str:
    text = (HERE / "templates" / name).read_text(encoding="utf-8")
    return translate_marked(text, lang)


def tracker(url: str, website: str) -> str:
    return TRACKER.substitute(url=url, website=website) if url else ""


def render(
    title: str,
    *,
    path: str = "/",
    lang: str = DEFAULT,
    content: str = "",
    scripts: tuple[str, ...] = (),
    navigation: bool = True,
    domain: str = "",
    tracking: str = "",
) -> str:
    """A whole page. Most pages have no content of their own, as the scripts fill them."""
    other = OTHER[lang]
    flag, short_name, full_name = LANGUAGE_NAMES[other]
    preview_name = translate(NAME, DEFAULT)
    slogan = translate(SLOGAN, DEFAULT)
    image = PREVIEW_IMAGE.substitute(domain=domain, name=preview_name, slogan=slogan)
    return Template(template("shell.html", lang)).substitute(
        root=root(path),
        lang=lang,
        title=translate(title, lang),
        preview_title=translate(title, DEFAULT),
        preview_name=preview_name,
        preview_text=translate(DESCRIPTION, DEFAULT),
        preview_image=image if domain else "",
        # "./" because an address with a colon would be another kind of link
        other_address=f"./{quote(path.lstrip('/'))}?{COOKIE}={other}",
        other=other,
        other_flag=flag,
        other_short=short_name,
        other_name=full_name,
        # Last, so that the page does not wait for another server
        scripts=(DICTIONARY if scripts and lang != "en" else "") + _scripts(scripts) + tracking,
        navigation=_navigation(path, lang) if navigation else "",
        content=content,
        year=datetime.now().astimezone().year,
        build=_build(lang),
    )


def _build(lang: str) -> str:
    if not VERSION:
        return translate("local build", lang)
    date = BUILD_DATE
    if lang == "bg":
        with suppress(ValueError):
            day = datetime.strptime(BUILD_DATE, "%d %b %Y")
            date = f"{day.day}.{day:%m.%Y} г."
    return f"{translate('version', lang)} {VERSION} ({date})"


def _scripts(names: tuple[str, ...]) -> str:
    shared = SHARED_SCRIPTS if "layout" in names else ()
    return "".join(
        [f'<link rel="modulepreload" href="static/js/{name}.js" />' for name in shared]
        + [f'<script type="module" src="static/js/{name}.js"></script>' for name in names]
    )


def _navigation(path: str, lang: str) -> str:
    current = "./" if path == "/" or path.startswith("/station/") else path.lstrip("/")
    links = "".join(
        f'<a href="{address}"{" aria-current='page'" if address == current else ""}>'
        f'<span class="icon" style="mask-image: url(static/icons/{icon}.svg)"></span>'
        f"{translate(name, lang)}</a>"
        for address, icon, name in NAVIGATION
    )
    return f'<nav aria-label="{translate("Pages", lang)}">{links}</nav>'
