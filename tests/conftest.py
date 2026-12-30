from dataclasses import replace
from itertools import count
from shutil import copyfile

import pytest
from fastapi.testclient import TestClient

from app import matcher
from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.helpers import DOMAIN, START, client_of


@pytest.fixture
def settings(tmp_path):
    return Settings(username="me", password="pässword", data_dir=tmp_path)


@pytest.fixture(scope="session")
def empty_database(tmp_path_factory):
    """Made once and then copied, as that is much faster than making it for each test."""
    database = Database(tmp_path_factory.mktemp("empty"))
    database.migrate()
    return database.path


@pytest.fixture
def db(settings, empty_database):
    database = Database(settings.data_dir)
    copyfile(empty_database, database.path)
    return database


@pytest.fixture
def anonymous(settings, db):
    """Not used as a context manager, so the background threads never start."""
    return TestClient(create_app(settings), follow_redirects=False)


@pytest.fixture
def client(anonymous):
    response = anonymous.post("/login", data={"username": "me", "password": "pässword"})
    assert response.status_code == 303
    return anonymous


@pytest.fixture
def numbered_songs(monkeypatch):
    """New songs get the IDs "1", "2" and so on, which are easier to read than GUIDs."""
    numbers = count(1)
    monkeypatch.setattr("app.names.uuid.uuid7", lambda: next(numbers))


@pytest.fixture
def clock(monkeypatch):
    """Moves the time forward by a number of seconds."""
    now = [matcher.now_ms()]
    monkeypatch.setattr(matcher, "now_ms", lambda: now[0])

    def forward(seconds):
        now[0] += int(seconds * 1000)

    return forward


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


@pytest.fixture
def visiting(public_app):
    return client_of(public_app)
