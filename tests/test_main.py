import logging
import threading

from fastapi.testclient import TestClient

from app.main import create_app
from app.sync import seed_stations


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
