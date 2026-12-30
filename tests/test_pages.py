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
            r"Радио Дневник · © 20\d\d · nedevski/radio-diary"
            r" · версия 0\.12 \(29\.12\.2026 г\.\)",
            text(page),
        )
        assert '<a href="https://github.com/nedevski/radio-diary"' in page


def test_in_english(client, build):
    client.cookies.set("lang", "en")
    footer = text(client.get("/login").text)
    assert footer.startswith("Radio Diary · ©")
    assert footer.endswith("· nedevski/radio-diary · version 0.12 (29 Dec 2026)")


def test_the_year_changes_while_the_app_runs(client, monkeypatch):
    class Later(pages.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2031, 1, 1, tzinfo=tz)

    monkeypatch.setattr(pages, "datetime", Later)
    footer = text(client.get("/login").text)
    assert "© 2031 ·" in footer
    assert footer.endswith("· локална версия")
