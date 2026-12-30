"""The HTML around every page: the header with its links, the scripts and the footer."""

import os
from datetime import datetime
from pathlib import Path
from string import Template

# Set in the image by the pipeline. See Dockerfile.
VERSION = os.environ.get("BUILD_VERSION", "")
BUILD_DATE = os.environ.get("BUILD_DATE", "")

HERE = Path(__file__).parent
SHELL = Template((HERE / "templates/shell.html").read_text(encoding="utf-8"))
# Address, icon and name of the pages in the header
NAVIGATION = (
    ("./", "radio", "Now playing"),
    ("plays", "history", "History"),
    ("stats", "chart", "Stats"),
)
# In the previews of shared links. Other sites need the whole address, so it needs the domain name.
PREVIEW_IMAGE = Template(
    '<meta property="og:image" content="https://$domain/static/social.png" />'
    '<meta property="og:image:width" content="1280" />'
    '<meta property="og:image:height" content="640" />'
    '<meta property="og:image:alt" content="Radio Diary: What’s Bulgaria listening to?" />'
    '<meta name="twitter:card" content="summary_large_image" />'
)
# Counts visitors with Umami. It leaves out what is after the ? in an address, because the pages
# change that for every filter, and it can have the text of a search.
TRACKER = Template(
    '<script defer src="$url" data-website-id="$website" data-exclude-search="true"></script>'
)
# Used by all pages. The browser loads them at once, instead of finding them one after the other.
SHARED_SCRIPTS = ("api", "dom", "format", "layout", "songs", "status")


def root(path: str) -> str:
    """The way back to the home page. All links are relative to it, however deep the address is."""
    return "../" * min(path.count("/") - 1, 20) or "./"


def template(name: str) -> str:
    return (HERE / "templates" / name).read_text(encoding="utf-8")


def tracker(url: str, website: str) -> str:
    return TRACKER.substitute(url=url, website=website) if url else ""


def render(
    title: str,
    *,
    path: str = "/",
    content: str = "",
    scripts: tuple[str, ...] = (),
    navigation: bool = True,
    domain: str = "",
    tracking: str = "",
) -> str:
    """A whole page. Most pages have no content of their own, as the scripts fill them."""
    return SHELL.substitute(
        root=root(path),
        title=title,
        preview_image=PREVIEW_IMAGE.substitute(domain=domain) if domain else "",
        # Last, so that the page does not wait for another server
        scripts=_scripts(scripts) + tracking,
        navigation=_navigation(title) if navigation else "",
        content=content,
        year=datetime.now().astimezone().year,
        build=f"version {VERSION} ({BUILD_DATE})" if VERSION else "local build",
    )


def _scripts(names: tuple[str, ...]) -> str:
    shared = SHARED_SCRIPTS if "layout" in names else ()
    return "".join(
        [f'<link rel="modulepreload" href="static/js/{name}.js" />' for name in shared]
        + [f'<script type="module" src="static/js/{name}.js"></script>' for name in names]
    )


def _navigation(title: str) -> str:
    links = "".join(
        f'<a href="{address}"{" aria-current='page'" if name == title else ""}>'
        f'<span class="icon" style="mask-image: url(static/icons/{icon}.svg)"></span>{name}</a>'
        for address, icon, name in NAVIGATION
    )
    return f'<nav aria-label="Pages">{links}</nav>'
