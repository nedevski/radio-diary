import re

import pytest

from app import pages


@pytest.fixture
def build(monkeypatch):
    monkeypatch.setattr(pages, "VERSION", "0.12")
    monkeypatch.setattr(pages, "BUILD_DATE", "29 Dec 2026")


def text(html):
    line = re.search(r"<footer.*?</footer>", html, re.S).group()
    return " ".join(re.sub("<.*?>", "", line, flags=re.S).split())


def test_on_every_page(client, build):
    for path in ("/", "/admin", "/login", "/does/not/exist"):
        page = client.get(path).text
        assert re.fullmatch(
            r"Radio Diary · Built by @nedevski · © 20\d\d · version 0\.12 \(29 Dec 2026\)",
            text(page),
        )
        assert '<a href="https://github.com/nedevski">@nedevski</a>' in page


def test_the_year_changes_while_the_app_runs(client, monkeypatch):
    class Later(pages.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2031, 1, 1, tzinfo=tz)

    monkeypatch.setattr(pages, "datetime", Later)
    assert "© 2031 · local build" in text(client.get("/login").text)
