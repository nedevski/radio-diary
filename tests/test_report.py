import logging

import pytest

from app.clock import now_ms
from app.names import create_song
from app.queries import STATES
from app.report import LOG_LINES, RecentLog


def test_report(client, db):
    now = now_ms()
    with db.connect() as conn:
        conn.executescript(
            f"""INSERT INTO stations (id, mount, name, sort_order) VALUES (1, 'A', 'One', 1);
            INSERT INTO sync_runs (station_id, ran_at, ok, error) VALUES (1, 1, 1, NULL);
            INSERT INTO sync_runs (station_id, ran_at, ok, error) VALUES (1, 2, 0, 'broken');
            INSERT INTO sync_runs (station_id, ran_at, ok, gap_from, gap_to)
                VALUES (1, 3, 1, 5, 6);
            INSERT INTO spotify_blocks (client_id, started_at, ends_at, reason, requests)
                VALUES ('secret id', 1, 2, 'QUOTA_EXCEEDED', 700);
            INSERT INTO external_requests VALUES ({now - 1000}, 'Spotify', 3),
                ({now - 1000}, 'Deezer', 4), ({now - 90_000_000}, 'Spotify', 9);"""
        )
    client.app.state.recent.handle(logging.LogRecord("x", 30, "", 1, "hello %s", ("me",), None))
    response = client.get("/api/admin/report")
    report = response.json()
    assert report["spotify"] == {
        "configured": False,
        "error": None,
        "blocked_until": None,
        "pending": {"songs": 0, "max_requests": 0},
        "requests": {"Spotify": 3, "Deezer": 4},
        "blocks": [{"started_at": 1, "ends_at": 2, "reason": "QUOTA_EXCEEDED", "requests": 700}],
    }
    assert [(run["ran_at"], run["error"]) for run in report["syncs"]] == [(3, None), (2, "broken")]
    assert report["system"]["database_bytes"] > 0
    assert (report["log"][0]["level"], report["log"][0]["text"]) == ("WARNING", "hello me")
    for private in ("secret id", client.app.state.settings.password):
        assert private not in response.text


def test_song_counts(client, db):
    songs = [
        ("matched", "spotify", None),
        ("matched", "spotify and deezer", 1),
        ("matched", None, 2),
        ("manual", "by hand", None),
        ("manual", None, None),
        ("unmatched", None, None),
        ("unmatched", None, None),
        ("pending", None, None),
    ]
    with db.transaction() as conn:
        for number, (status, spotify_id, deezer_id) in enumerate(songs):
            song_id = create_song(conn, "Artist", f"Title {number}", 1)
            conn.execute(
                "UPDATE songs SET match_status = ?, spotify_id = ?, deezer_id = ? WHERE id = ?",
                (status, spotify_id, deezer_id, song_id),
            )
    assert client.get("/api/admin/report").json()["songs"] == {
        "total": 8,
        "matched": 4,
        "with_spotify": 3,
        "states": dict.fromkeys(STATES, 0)
        | {"complete": 3, "not_on_spotify": 1, "no_match": 1, "review": 2, "waiting": 1},
    }


def test_only_the_owner_sees_it(anonymous):
    assert anonymous.get("/admin").headers["location"] == "login?next=admin"
    assert anonymous.get("/api/admin/report").status_code == 401


@pytest.mark.parametrize("propagate", [True, False])
def test_recent_log(monkeypatch, propagate):
    monkeypatch.setattr(logging.getLogger("uvicorn"), "propagate", propagate)
    recent = RecentLog()
    recent.start()
    try:
        for number in range(LOG_LINES + 5):
            logging.getLogger("app.test").warning("line %s", number)
        try:
            raise ValueError("oops")
        except ValueError:
            logging.getLogger("uvicorn.error").exception("failed")
    finally:
        recent.stop()
    logging.getLogger("app.test").warning("not kept")
    lines = recent.latest()
    assert len(lines) == LOG_LINES
    assert "ValueError: oops" in lines[0]["text"]
    assert lines[1]["text"] == f"line {LOG_LINES + 4}"
