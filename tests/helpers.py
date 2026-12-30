"""Test data and stand-ins for the other services, used by several test files."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.clock import DAY
from app.feed import Entry
from app.matcher import Matcher
from app.names import resolve
from app.spotify import SpotifyClient
from app.sync import save_entries
from app.tracks import Track

FIXTURES = Path(__file__).parent / "fixtures"
DOMAIN = "radio.example.com"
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


class FakeSpotify:
    configured = True
    blocked_until = None

    def __init__(self, answers=()):
        self.answers = list(answers)
        self.searches = []

    def search(self, text):
        self.searches.append(text)
        answer = self.answers.pop(0) if self.answers else []
        if isinstance(answer, Exception):
            raise answer
        return answer

    find_recording = SpotifyClient.find_recording


class FakeDeezer:
    """Finds the given tracks, by search text."""

    def __init__(self, tracks=None):
        self.tracks = tracks or {}
        self.searches = []

    def search(self, text, limit=10):
        self.searches.append(text)
        return self.tracks.get(text, [])

    def track(self, track_id):
        return None


def new_matcher(db, spotify, deezer=None):
    return Matcher(db, spotify, deezer or FakeDeezer())


def track(artist, title, isrc=None, id=None):
    return Track(id or f"{artist}-{title}", tuple(artist.split(", ")), title, isrc)


def add(db, artist, title, station=1):
    with db.transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO stations (id, mount, name, sort_order) VALUES (?, ?, ?, 1)",
            (station, str(station), str(station)),
        )
        return resolve(conn, station, Entry(1, artist, title), 1)["song_id"]


def songs(db):
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM songs ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def client_of(app, address="172.18.0.2", host=DOMAIN):
    return TestClient(app, f"http://{host}", follow_redirects=False, client=(address, 1))
