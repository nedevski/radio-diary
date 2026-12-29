from itertools import count
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path):
    return Settings(username="me", password="pässword", data_dir=tmp_path)


@pytest.fixture
def db(settings):
    database = Database(settings.data_dir)
    database.migrate()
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
