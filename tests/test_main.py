import logging
import re
import threading
from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import create_app
from app.sync import seed_stations
from tests.helpers import DOMAIN, client_of


def test_background_work_runs_as_long_as_the_app(settings, db, monkeypatch):
    synced = threading.Event()
    mounts = []

    def fetch(mount):
        mounts.append(mount)
        synced.set()
        return []

    monkeypatch.setattr("app.main.fetch", fetch)
    seed_stations(db, (("One", "A"),))
    app = create_app(settings)
    state = app.state
    threads = (state.syncer._thread, state.matcher._thread)
    with TestClient(app) as client:
        assert synced.wait(5)
        assert all(thread.is_alive() for thread in threads)
        logging.getLogger("app.test").warning("kept")
        assert client.get("/health").status_code == 200
    assert mounts == ["A"]
    assert not any(thread.is_alive() for thread in threads)
    logging.getLogger("app.test").warning("not kept")
    texts = [line["text"] for line in state.recent.latest()]
    assert "kept" in texts
    assert "not kept" not in texts


def test_pages_may_show_the_player_of_spotify(client):
    script = client.get("/static/js/player.js").text
    [site] = re.findall(r'const SPOTIFY = "(.+?)"', script)
    policy = client.get("/").headers["content-security-policy"]
    assert f"frame-src {site};" in policy
    # Its messages are used directly, so that no script of another site is needed.
    assert "script-src" not in policy
    assert "autoplay" in re.search(r'allow: "(.+?)"', script).group(1)


def test_shared_links_have_a_preview(visiting, anonymous):
    image = f"https://{DOMAIN}/static/social.png"
    visiting.cookies.set("lang", "en")  # makes no difference, as other sites do not send it
    for path, title in (("/", "В ефир"), ("/song/1", "Песен"), ("/login", "Вход")):
        html = visiting.get(path).text
        assert f'<meta property="og:title" content="{title} · Радио Дневник" />' in html
        assert f'<meta property="og:image" content="{image}" />' in html
    response = visiting.get("/static/social.png")
    assert response.headers["content-type"] == "image/png"
    # Without a domain name, the whole address of the image is not known
    html = anonymous.get("/login").text
    assert "og:title" in html
    assert "og:image" not in html


def test_login_page_has_the_splash_image_of_its_language(anonymous):
    for lang in ("bg", "en"):
        anonymous.cookies.set("lang", lang)
        assert f'src="static/splash-{lang}.svg"' in anonymous.get("/login").text
        response = anonymous.get(f"/static/splash-{lang}.svg")
        assert response.headers["content-type"] == "image/svg+xml"


def test_umami_counts_visitors_but_not_the_owner(settings, public_app):
    website = "94db1cb1-74f4-4a40-ad6c-962362670409"
    umami = replace(
        settings,
        public_access=True,
        umami_script_url="https://umami.example.com:3000/script.js",
        umami_website_id=website,
    )
    client = client_of(create_app(umami))
    for path in ("/", "/song/1", "/login"):
        response = client.get(path)
        assert 'src="https://umami.example.com:3000/script.js"' in response.text
        assert f'data-website-id="{website}"' in response.text
        policy = response.headers["content-security-policy"].split("; ")
        assert "script-src 'self' https://umami.example.com:3000" in policy
        assert "connect-src 'self' https://umami.example.com:3000" in policy
    client.post("/login", data={"username": "me", "password": "pässword"})
    for path in ("/", "/admin", "/login"):
        response = client.get(path)
        assert response.status_code == 200
        assert "umami" not in response.text


def test_nothing_is_loaded_from_umami_without_its_settings(visiting):
    response = visiting.get("/")
    assert "data-website-id" not in response.text
    assert "script-src" not in response.headers["content-security-policy"]
