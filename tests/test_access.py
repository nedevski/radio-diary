import json
import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import access, limits
from app.limits import Limiter, visitor
from app.main import create_app
from tests.test_stats import START

LOGIN = {"username": "me", "password": "pässword"}
DOMAIN = "radio.example.com"
PUBLIC = {
    "/",
    "/plays",
    "/stats",
    "/song",
    "/api/status",
    "/api/dashboard",
    "/api/plays",
    "/api/stats",
    "/api/stats/songs",
    "/api/stats/details",
    "/api/songs/{song_id}",
}
ALWAYS = {("GET", "/health"), ("GET", "/login"), ("POST", "/login")}


@pytest.fixture
def public_app(settings, db):
    with db.connect() as conn:
        conn.executescript(
            f"""INSERT INTO stations (id, mount, name, sort_order) VALUES (1, 'SECRET_M', 'One', 1);
            INSERT INTO songs (id, artist, title, main_artist, artist_key, title_key, match_status,
                favorited_at, created_at) VALUES (1, 'A', 'B', 'A', 'a', 'b', 'unmatched', 1, 1);
            INSERT INTO radio_names (id, song_id, artist_raw, title_raw, match_key)
                VALUES (1, 1, 'A', 'B', 'a|b');
            INSERT INTO plays (station_id, radio_name_id, started_at, local_date, local_hour)
                VALUES (1, 1, {START}, '2026-01-05', 12);
            INSERT INTO sync_runs (station_id, ran_at, ok, error)
                VALUES (1, 1, 0, 'inner detail');"""
        )
    app = create_app(replace(settings, public_access=True, domain=DOMAIN))
    app.state.matcher.error = "rejected key"
    return app


def client_of(app, address="172.18.0.2", host=DOMAIN):
    return TestClient(app, f"http://{host}", follow_redirects=False, client=(address, 1))


@pytest.fixture
def visiting(public_app):
    return client_of(public_app)


def every_route(app):
    def walk(routes, prefix=""):
        for route in routes:
            inner = getattr(route, "original_router", None)
            if inner is not None:
                yield from walk(inner.routes, prefix)
            elif getattr(route, "methods", None):
                for method in route.methods:
                    yield method, prefix + route.path

    return set(walk(app.routes))


@pytest.mark.parametrize("public", [False, True])
def test_every_address_needs_the_login_unless_listed(settings, db, public_app, monkeypatch, public):
    monkeypatch.setattr(access, "REQUESTS_PER_MINUTE", 1000)
    if public:
        app = create_app(replace(settings, public_access=True, domain=DOMAIN))
    else:
        app = create_app(settings)
    routes = every_route(app)
    assert {("PUT", "/api/admin/names/{name_id}/track"), ("GET", "/match")} <= routes
    assert {path for _, path in routes} >= PUBLIC
    http = client_of(app)
    opened = set()
    for method, path in routes:
        response = http.request(method, re.sub(r"\{\w+\}", "1", path))
        login = response.headers.get("location", "").startswith("login")
        if response.status_code != 401 and not login:
            opened.add((method, path))
    expected = ALWAYS - {("POST", "/login")}  # an empty login goes back to the login page
    assert opened == expected | ({("GET", path) for path in PUBLIC} if public else set())


def test_visitors_get_no_private_fields(visiting):
    for path in ("status", "plays", "dashboard?station=1", "songs/1", "stats/songs?range=lifetime"):
        response = visiting.get(f"/api/{path}")
        assert response.status_code == 200
        for private in ("favourite", "mount", "SECRET_M", '"me"', "inner detail", "rejected key"):
            assert private not in response.text, path
        assert response.headers["cache-control"] == "private, no-cache"
    assert visiting.get("/api/status").json()["user"] is None
    assert "noindex" in visiting.get("/").headers["x-robots-tag"]


def test_owner_and_visitors_do_not_share_answers(visiting):
    assert "favourite" not in visiting.get("/api/songs/1").text
    visiting.post("/login", data=LOGIN)
    assert visiting.get("/api/songs/1").json()["song"]["favourite"] is True
    status = visiting.get("/api/status").json()
    assert status["user"] == "me"
    assert status["sync_problems"][0]["error"] == "inner detail"
    visiting.cookies.clear()
    assert "favourite" not in visiting.get("/api/songs/1").text


def test_answers_for_visitors_are_cached(visiting, db):
    before = visiting.get("/api/songs/1").json()
    with db.connect() as conn:
        conn.execute("UPDATE songs SET title = 'New'")
    assert visiting.get("/api/songs/1").json() == before
    assert visiting.get("/api/songs/2").status_code == 404


def test_visitors_cannot_change_anything(visiting, db):
    answer = visiting.put("/api/songs/1/favourite", json={"favourite": False})
    assert answer.status_code == 401
    assert visiting.delete("/api/admin/stations/1").status_code == 401
    with db.connect() as conn:
        assert conn.execute("SELECT favorited_at FROM songs").fetchone()[0] == 1
        assert conn.execute("SELECT deleted_at FROM stations").fetchone()[0] is None


def test_the_host_header_does_not_open_addresses(visiting, settings):
    private = client_of(create_app(settings))  # allows any host
    for host in ("x/static/", "x/static/?", "x/health?", "x/api/status#"):
        assert visiting.get("/api/favourites", headers={"host": host}).status_code == 403
        assert private.get("/api/favourites", headers={"host": host}).status_code == 401
    for path in ("/static/../api/favourites", "/static/%2e%2e/api/favourites", "/api/favourites/"):
        assert visiting.get(path).status_code in (401, 404)


def test_only_the_domain_serves_the_app(public_app):
    paths = ("/", "/login", "/health", "/static/app.css", "/api/status")
    for host in ("192.168.1.5:8080", "localhost", f"x.{DOMAIN}", f"{DOMAIN}.evil.example"):
        http = client_of(public_app, host=host)
        assert [http.get(path).status_code for path in paths] == [403] * len(paths)
        assert http.post("/login", data=LOGIN).status_code == 403
        # The proxy's other headers do not help
        assert http.get("/", headers={"x-forwarded-host": DOMAIN}).status_code == 403
    for host in (DOMAIN, DOMAIN.upper(), f"{DOMAIN}:8443"):
        http = client_of(public_app)
        assert http.get("/api/status", headers={"host": host}).status_code == 200


def test_docker_can_check_the_health(public_app):
    inside = client_of(public_app, "127.0.0.1", "127.0.0.1:8000")
    assert inside.get("/health").status_code == 200
    assert inside.get("/").status_code == 403


def test_logging_out_ends_copies_of_the_cookie(settings, db):
    http = client_of(create_app(settings))
    http.post("/login", data=LOGIN)
    stolen = dict(http.cookies)
    http.post("/logout")
    for app in (http.app, create_app(settings)):  # also after a restart
        assert TestClient(app, cookies=stolen).get("/api/status").status_code == 401


@pytest.mark.parametrize(
    ("headers", "allowed"),
    [
        ({}, True),
        ({"sec-fetch-site": "same-origin"}, True),
        ({"sec-fetch-site": "same-site", "origin": "http://testserver"}, False),
        ({"sec-fetch-site": "cross-site"}, False),
        ({"origin": "http://testserver"}, True),
        ({"origin": "https://evil.example"}, False),
        ({"origin": "null"}, False),
    ],
)
def test_changes_from_other_sites_are_refused(client, headers, allowed):
    response = client.put("/api/songs/9/favourite", json={"favourite": True}, headers=headers)
    assert response.status_code == (404 if allowed else 403)


def test_large_requests_are_refused(client):
    assert client.post("/login", content=b"x" * 70_000).status_code == 413
    assert client.post("/login", content=iter([b"x"])).status_code == 411


def test_wrong_passwords_are_limited_per_visitor(public_app, monkeypatch):
    async def no_wait(_):
        pass

    monkeypatch.setattr("app.main.asyncio.sleep", no_wait)
    http = client_of(public_app)
    stranger, owner = {"x-forwarded-for": "9.9.9.9"}, {"x-forwarded-for": "8.8.8.8"}
    wrong = LOGIN | {"password": "x"}
    for _ in range(10):
        response = http.post("/login", data=wrong, headers=stranger)
        assert "failed=1" in response.headers["location"]
    # The right password does not help either, and a made up address makes no difference.
    made_up = {"x-forwarded-for": "8.8.8.8, 9.9.9.9"}
    for headers in (stranger, made_up):
        response = http.post("/login", data=LOGIN, headers=headers)
        assert "failed=wait" in response.headers["location"]
    assert http.post("/login", data=LOGIN, headers=owner).headers["location"] == "./"


def test_requests_are_limited_for_visitors_only(public_app):
    http = client_of(public_app)
    codes = [http.get("/plays").status_code for _ in range(access.REQUESTS_PER_MINUTE + 1)]
    assert codes[-2:] == [200, 429]
    assert http.get("/plays", headers={"x-forwarded-for": "8.8.8.8"}).status_code == 200
    http.post("/login", data=LOGIN, headers={"x-forwarded-for": "8.8.8.8"})
    assert http.get("/plays").status_code == 200


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        ("9.9.9.9", "1.1.1.1", "9.9.9.9"),  # not from a proxy, so the header means nothing
        ("172.18.0.2", "1.1.1.1, 9.9.9.9", "9.9.9.9"),
        ("172.18.0.2", "1.1.1.1, 9.9.9.9, 172.18.0.3", "9.9.9.9"),
        ("::ffff:172.18.0.2", "9.9.9.9", "9.9.9.9"),
        ("172.18.0.2", "", "172.18.0.2"),
        ("172.18.0.2", "nonsense", "172.18.0.2"),
        ("172.18.0.2", "2001:db8::1:2", "2001:db8::/64"),
        ("testclient", "9.9.9.9", "testclient"),
    ],
)
def test_visitor_address(peer, forwarded, expected):
    assert visitor(peer, forwarded) == expected


def test_limiter_starts_again_and_stays_small(monkeypatch):
    now = 100.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    monkeypatch.setattr(limits, "MAX_ENTRIES", 3)
    limiter = Limiter(1, 60)
    assert limiter.allow("a") and not limiter.allow("a")
    now += 61
    assert limiter.allow("a")
    for who in "bcdef":
        limiter.allow(who)
    assert len(limiter._counts) == 3


def test_private_fields_are_removed_everywhere():
    value = {"a": [{"favourite": True, "b": {"mount": "x", "c": 1}}]}
    assert json.dumps(access.without_private(value)) == '{"a": [{"b": {"c": 1}}]}'
