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
# Used by all pages. The browser loads them at once, instead of finding them one after the other.
SHARED_SCRIPTS = ("api", "dom", "format", "layout", "songs", "status")


def root(path: str) -> str:
    """The way back to the home page. All links are relative to it, however deep the address is."""
    return "../" * min(path.count("/") - 1, 20) or "./"


def template(name: str) -> str:
    return (HERE / "templates" / name).read_text(encoding="utf-8")


def render(
    title: str,
    *,
    path: str = "/",
    content: str = "",
    scripts: tuple[str, ...] = (),
    navigation: bool = True,
) -> str:
    """A whole page. Most pages have no content of their own, as the scripts fill them."""
    return SHELL.substitute(
        root=root(path),
        title=title,
        scripts=_scripts(scripts),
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
