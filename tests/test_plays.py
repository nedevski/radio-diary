import re
from pathlib import Path

import pytest

from app.config import parse_stations
from app.feed import Entry
from app.sync import save_entries

DAY = 24 * 3600 * 1000
START = 1_798_581_600_000  # 2026-12-30 00:00 in Sofia


def fill(db, settings, plays):
    """plays: (station, time, artist, title)"""
    with db.transaction() as conn:
        for station in sorted({play[0] for play in plays}):
            conn.execute(
                "INSERT INTO stations (id, mount, name, sort_order) VALUES (?, ?, ?, ?)",
                (station, f"M{station}", f"Station {station}", -station),
            )
            entries = [Entry(*play[1:], radio_id="R1") for play in plays if play[0] == station]
            save_entries(conn, station, entries, settings.timezone, START + 100 * DAY)


def titles(response):
    return [play["song"]["title"] for play in response.json()["plays"]]


def test_filters(client, db, settings):
    fill(
        db,
        settings,
        [
            (1, START - 1, "A", "last of the 29th"),
            (1, START, "A", "first of the 30th"),
            (2, START + 1, "Б", "песен"),
        ],
    )
    assert titles(client.get("/api/plays")) == ["песен", "first of the 30th", "last of the 29th"]
    assert titles(client.get("/api/plays?day=2026-12-30")) == ["песен", "first of the 30th"]
    assert titles(client.get("/api/plays?day=2026-12-30&station=1")) == ["first of the 30th"]
    assert titles(client.get("/api/plays?day=2020-01-01")) == []

    play = client.get("/api/plays?station=2").json()["plays"][0]
    assert play["station"] == "Station 2"
    assert play["radio_id"] == "R1"
    assert play["radio_name"] == "Б - песен"
    assert play["song"]["spotify_id"] is None


def test_load_more_has_no_duplicates_or_holes(client, db, settings):
    # Both stations play at the same moments, and songs keep arriving while paging.
    fill(db, settings, [(s, START + i, "A", f"{s}-{i}") for s in (1, 2) for i in range(60)])
    seen, cursor, number = [], "", 0
    while cursor is not None:
        response = client.get(f"/api/plays?limit=7&day=2026-12-30{cursor}")
        seen += [play["id"] for play in response.json()["plays"]]
        cursor = response.json()["next"] and f"&before={response.json()['next']}"
        number += 1
        with db.transaction() as conn:
            new = Entry(START + 1000 + number, "A", f"new {number}")
            save_entries(conn, 1, [new], settings.timezone, START + DAY)
    assert len(seen) == len(set(seen)) == 120


def test_exactly_one_page(client, db, settings):
    fill(db, settings, [(1, START + i, "A", str(i)) for i in range(100)])
    response = client.get("/api/plays").json()
    assert len(response["plays"]) == 100
    assert response["next"] is None


@pytest.mark.parametrize(
    "bad", ["day=yesterday", "before=x", "before=1_2;", "limit=0", "limit=101", "station=x"]
)
def test_bad_parameters(client, bad):
    assert client.get(f"/api/plays?{bad}").status_code == 422


def test_deleted_station_is_hidden(client, db, settings):
    fill(db, settings, [(1, START, "A", "kept"), (2, START, "A", "hidden")])
    with db.connect() as conn:
        conn.execute("UPDATE stations SET deleted_at = 1 WHERE id = 2")
        conn.execute("UPDATE stations SET active = 0 WHERE id = 1")
    assert titles(client.get("/api/plays")) == ["kept"]
    assert client.get("/api/plays?station=2").status_code == 404
    assert client.get("/api/plays?station=9").status_code == 404


def test_status(client, db, settings):
    fill(db, settings, [(1, START, "A", "B"), (2, START, "A", "B")])
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO sync_runs (station_id, ran_at, ok, error) VALUES (?, ?, ?, ?)",
            [(1, 10, 1, None), (1, 20, 0, "broken"), (2, 5, 0, "old"), (2, 15, 1, None)],
        )
    status = client.get("/api/status").json()
    assert [station["name"] for station in status["stations"]] == ["Station 2", "Station 1"]
    assert status["last_sync"] == 15
    assert status["sync_problems"] == [{"station": "Station 1", "error": "broken", "last_ok": 10}]
    assert status["timezone"] == "Europe/Sofia"
    assert status["user"] == "me"


def test_station_logos(client, db):
    """Every default station has a logo, named after its mount. Others have none."""
    example = (Path(__file__).parent.parent / ".env.example").read_text(encoding="utf-8")
    default = re.search(r"^STATIONS=(.+)$", example, re.MULTILINE)[1]
    stations = [*parse_stations(default), ("Other", "OTHER", True)]
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO stations (name, mount, spotify_lookups, sort_order) VALUES (?, ?, ?, 1)",
            stations,
        )
    *known, other = client.get("/api/status").json()["stations"]
    assert len(known) == 5
    for station in known:
        assert station["logo"] == f"static/logos/{station['mount']}.svg"
        response = client.get(f"/{station['logo']}")
        assert response.headers["content-type"].startswith("image/svg+xml")
        assert 'viewBox="0 0 54 54"' in response.text
    assert other["logo"] is None


def test_pages(client):
    page = client.get("/plays")
    assert "<title>Songs · Radio Diary</title>" in page.text
    assert 'src="static/plays.js"' in page.text
    assert client.get("/static/plays.js").headers["content-type"].startswith("text/javascript")
