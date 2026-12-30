import time
from dataclasses import replace

import pytest

from app.auth import COOKIE, Auth, load_secret, safe_next

GOOD = {"username": "me", "password": "pässword"}


def test_health_needs_no_login(anonymous):
    assert anonymous.get("/health").status_code == 200


def test_everything_else_needs_the_login(anonymous):
    response = anonymous.get("/?station=1&x=2")
    assert response.status_code == 303
    assert response.headers["location"] == "login?next=%3Fstation%3D1%26x%3D2"
    assert anonymous.get("/api/favourites").status_code == 401
    assert anonymous.get("/admin").status_code == 303
    assert anonymous.get("/station/1").headers["location"] == "../login?next=station%2F1"


def test_login_and_logout(anonymous):
    bad = anonymous.post("/login", data=GOOD | {"password": "x"})
    assert bad.headers["location"].startswith("login?failed=password")
    assert COOKIE not in anonymous.cookies

    good = anonymous.post("/login", data=GOOD | {"next": "?station=1"})
    assert good.headers["location"] == "./?station=1"
    cookie = good.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie
    assert anonymous.get("/").status_code == 200

    assert anonymous.post("/logout").headers["location"] == "login"
    assert anonymous.get("/").status_code == 303


def test_cookie_is_secure_behind_an_https_proxy(anonymous):
    response = anonymous.post("/login", data=GOOD, headers={"x-forwarded-proto": "https"})
    assert "Secure" in response.headers["set-cookie"]


def test_session_survives_a_restart_but_not_a_new_password(settings, db):
    session = Auth(settings, db).create_session()
    assert Auth(settings, db).check_session(session)
    assert not Auth(replace(settings, password="new"), db).check_session(session)


@pytest.mark.parametrize("cookie", [None, "", ".", "x", "99999999999.x", "é.é", "9" * 5000])
def test_bad_sessions(settings, db, cookie):
    assert not Auth(settings, db).check_session(cookie)


def test_expired_session(settings, db, monkeypatch):
    auth = Auth(settings, db)
    session = auth.create_session()
    later = time.time() + 91 * 24 * 3600
    monkeypatch.setattr(time, "time", lambda: later)
    assert not auth.check_session(session)


@pytest.mark.parametrize(
    "target",
    [
        "https://evil.example",
        "//evil.example",
        "/x",
        "plays\n",
        "",
        "station/",
        "station//x",
        "song//x",
    ],
)
def test_next_stays_in_the_app(target):
    assert safe_next(target) == "./"


@pytest.mark.parametrize(
    "target",
    [
        "plays?station=1&day=2026-12-29",
        "?station=2",
        "admin?tab=stations",
        "match",
        "station/12",
        "song/01a2-c3",
    ],
)
def test_next_pages(target):
    assert safe_next(target) == f"./{target}"


def test_pages_take_no_parameters(client):
    assert client.get("/?name=login").text == client.get("/").text


def test_an_empty_secret_is_replaced(settings):
    path = settings.data_dir / "session.secret"
    path.touch()
    secret = load_secret(settings)
    assert len(secret) == 64
    assert load_secret(settings) == path.read_text() == secret
    assert [file.name for file in settings.data_dir.iterdir()] == [path.name]
