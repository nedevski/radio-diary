import ast
import json
import re
from pathlib import Path

import pytest

from app import pages
from app.api import NO_SONG
from app.language import dictionary, translate
from app.main import PAGES
from app.spotify import RateLimited

APP = Path(pages.HERE)
SCRIPTS = [path for path in APP.glob("static/js/**/*.js") if path.name != "i18n.js"]
STRING = r'"((?:[^"\\]|\\.)*)"'
CYRILLIC = re.compile("[а-яА-Я]")
# Names, technical words and short periods ("1W", "All") that are the same in both languages
SAME = {"Content-Type", "Escape", "Enter", "Spotify", "Deezer", "YouTube", "Python", "All"} | {
    f"Arrow{direction}" for direction in ("Left", "Right", "Up", "Down")
}
# Calls whose text can end up on a page, and which argument has it
MESSAGES = {
    "HTTPException": 1,
    "refuse": 2,
    "SpotifyError": 0,
    "KeysRejected": 0,
    "DeezerError": 0,
    "FeedError": 0,
}


def read(path):
    return path.read_text(encoding="utf-8")


def without_comments(script):
    script = re.sub(r"/\*.*?\*/", "", script, flags=re.S)
    return re.sub(r"(^|\s)//.*", "", script)


def script_texts(pattern):
    return {
        json.loads(f'"{text}"')
        for path in SCRIPTS
        for text in re.findall(pattern + STRING, without_comments(read(path)))
    }


def template_texts():
    texts = {
        " ".join(text.split())
        for path in APP.glob("templates/*.html")
        for text in re.findall(r"\[\[(.+?)\]\]", read(path), re.S)
    }
    texts |= {name for _, _, name in pages.NAVIGATION} | {title for _, title in PAGES.values()}
    return (
        texts
        | {pages.NAME, pages.SLOGAN, pages.DESCRIPTION}
        | {
            "Log in",
            "Page not found",
            "Pages",
            "version",
            "local build",
        }
    )


def message(node):
    """The text of an argument, with {} for the parts that change. Nothing for a variable."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else "{}" for part in node.values
        )
    return None


def server_messages():
    found = set()
    for path in APP.glob("*.py"):
        for node in ast.walk(ast.parse(read(path))):
            if isinstance(node, ast.Dict):  # {"detail": "…"}
                pairs = zip(node.keys, node.values, strict=True)
                found |= {message(value) for key, value in pairs if message(key) == "detail"}
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", "")
            if name in MESSAGES and len(node.args) > MESSAGES[name]:
                found.add(message(node.args[MESSAGES[name]]))
    return found - {None}


def test_every_text_is_translated():
    texts = script_texts(r"\bt\(\s*") | template_texts()
    assert len(texts) > 200
    assert texts == set(dictionary()["texts"])


def test_every_counted_word_is_translated():
    words = script_texts(r"\bplural\([^\"\n]*?,\s*")
    assert words == set(dictionary()["plurals"])
    assert all(len(forms) == 2 for forms in dictionary()["plurals"].values())


def test_every_message_of_the_server_is_translated():
    messages = server_messages()
    assert len(messages) > 30
    assert messages <= set(dictionary()["server"])
    assert {NO_SONG, str(RateLimited(5)).replace("5", "{}")} <= set(dictionary()["server"])


def test_no_text_is_left_out():
    """A text that starts with a capital letter is shown, so it has to go through t()."""
    for path in SCRIPTS:
        script = re.sub(r"\bt\(\s*" + STRING, "", without_comments(read(path)))
        texts = {text for text in re.findall(STRING, script) if re.match("[A-Z][a-z]", text)}
        assert not {text for text in texts - SAME if "system-ui" not in text}, path.name


@pytest.mark.parametrize("part", ["texts", "server"])
def test_the_parts_that_change_are_kept(part):
    for text, translation in dictionary()[part].items():
        assert CYRILLIC.search(translation) or translation in {"Mount"}, text
        places = [sorted(re.findall(r"\{\w*\}", side)) for side in (text, translation)]
        assert places[0] == places[1], text


def test_bulgarian_is_the_default(client):
    page = client.get("/plays", headers={"accept-language": "en-US,en;q=0.9"}).text
    assert '<html lang="bg">' in page
    assert "<title>История · Радио Дневник</title>" in page
    assert 'href="./plays?lang=en"' in page
    assert "static/flags/us.svg" in page


def test_changing_the_language(client):
    answer = client.get("/plays?q=a%26b&lang=en&station=1")
    assert answer.status_code == 303
    assert answer.headers["location"] == "./plays?q=a%26b&station=1"
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("lang=en;")
    assert "Secure" not in cookie

    page = client.get("/plays").text
    assert '<html lang="en">' in page
    assert "<title>History · Radio Diary</title>" in page
    assert 'href="./plays?lang=bg"' in page
    assert "static/flags/bg.svg" in page

    client.get("/?lang=bg")
    assert '<html lang="bg">' in client.get("/plays").text


def test_changing_the_language_with_https_and_deeper_addresses(client):
    answer = client.get("/song/abc?lang=en", headers={"x-forwarded-proto": "https"})
    assert answer.headers["location"] == "../song/abc"
    assert "Secure" in answer.headers["set-cookie"]


def test_an_unknown_language_is_ignored(client):
    assert client.get("/plays?lang=de").status_code == 200
    client.cookies.set("lang", "de")
    assert '<html lang="bg">' in client.get("/plays").text


def test_the_address_cannot_become_another_kind_of_link(client):
    page = client.get("/javascript:alert(1)")
    assert page.status_code == 404
    assert 'href="./javascript%3Aalert%281%29?lang=en"' in page.text


def test_login_and_missing_pages(anonymous, client):
    for lang, login, missing in (
        ("bg", "Потребителско име", "Страницата не е намерена"),
        ("en", "Username", "Page not found"),
    ):
        client.cookies.set("lang", lang)
        assert login in client.get("/login").text
        assert missing in client.get("/does/not/exist").text
        assert 'class="tune-in" href="./"' in client.get("/does/not/exist").text
        for path in ("/login", "/does/not/exist"):
            assert "[[" not in client.get(path).text


@pytest.mark.parametrize("lang", ["bg", "en"])
def test_the_current_page_is_marked(client, lang):
    client.cookies.set("lang", lang)
    for path, current in (("/", "./"), ("/station/1", "./"), ("/plays", "plays")):
        marked = re.findall(r'<a href="([^"]*)" aria-current', client.get(path).text)
        assert marked == [current]
    assert "aria-current" not in client.get("/favourites").text


def test_the_api_stays_in_english(client):
    """So that the answers for visitors are the same in both languages. The pages translate them."""
    client.cookies.set("lang", "bg")
    assert client.get("/api/songs/none").json() == {"detail": NO_SONG}


def test_unknown_texts_stay_in_english():
    assert translate("Something new", "bg") == "Something new"


def test_the_shortcuts_for_a_period():
    script = read(APP / "static/js/period.js")
    shortcuts = re.findall(rf'\["(\w+)", t\({STRING}\), {STRING}, ', script)
    assert shortcuts[0] == ("today", "Today", "1D")
    assert [short for _, _, short in shortcuts] == [
        "1D",
        "1W",
        "1M",
        "3M",
        "6M",
        "1Y",
        "YTD",
        "All",
    ]
    names = [translate(name, "bg") for _, name, _ in shortcuts]
    assert names[:2] == ["Днес", "Седмица"]
    assert all(CYRILLIC.search(name) for name in names)
