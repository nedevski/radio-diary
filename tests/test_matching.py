import json
from dataclasses import replace

import pytest

from app import matching, queries
from app.feed import Entry
from app.matching import Matcher, apply_track, best_track, search_texts
from app.names import resolve
from app.spotify import KeysRejected, RateLimited, SpotifyError, Track, parse_track
from tests.conftest import FIXTURES

SAMPLES = json.loads((FIXTURES / "spotify_search.json").read_text(encoding="utf-8"))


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


@pytest.fixture
def clock(monkeypatch):
    """Moves the time forward by a number of seconds."""
    now = [matching.now_ms()]
    monkeypatch.setattr(matching, "now_ms", lambda: now[0])

    def forward(seconds):
        now[0] += int(seconds * 1000)

    return forward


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


def test_real_samples():
    """The first search for 128 songs that were on air on 2026-12-29, checked by hand."""
    found, different, missing = 0, [], []
    for sample in SAMPLES:
        tracks = [parse_track(item) for item in sample["tracks"]]
        match = best_track(sample["artist"], sample["title"], tracks)
        name = f"{sample['artist']} - {sample['title']}"
        if match is None:
            missing.append(name)
        else:
            found += 1
            if match[1] < 1:
                different.append((name, f"{match[0].artists[0]} - {match[0].title}"))
    assert len(SAMPLES) == 128
    assert found == 112
    assert different == [
        (
            "GREEN DAY - WAKE UP WHEN SEPTEMBER ENDS",
            "Green Day - Wake Me up When September Ends",
        ),
        (
            "ДОНИ И МОМЧИЛ - ШАПКА НА ЦВЕТНИ ПЕТНА",
            "Doni i Momchil - Shapka na cvetni petna",
        ),
        ("МАРИЯ ИЛИЕВА - СУПЕР ЖЕНА", "Maria Ilieva - СуперЖена"),
    ]
    assert "ВАСИЛ НАЙДЕНОВ - КАЗАХ ЛИ ТИ КОЛКО СИ КРАСИВА." in missing
    assert "IRON MAIDEN / BRUCE DICKINSON - TEARS OF THE DRAGON" in missing


def test_search_texts():
    assert search_texts("ГРАФА", "УТРЕ ОТНОВО") == ["ГРАФА УТРЕ ОТНОВО", "grafa utre otnovo"]
    assert search_texts("QUEEN", "INNUENDO") == ["QUEEN INNUENDO"]
    assert search_texts("INNA & SEAN PAUL", "Up (Remix)") == ["INNA SEAN PAUL Up Remix", "inna up"]


def test_covers_are_not_accepted():
    cover = track("Rock Heroes", "Touch Too Much (as made famous by AC/DC)")
    real = track("AC/DC", "Touch Too Much")
    assert best_track("AC / DC", "TOUCH TOO MUCH", [cover]) is None
    assert best_track("AC / DC", "TOUCH TOO MUCH", [cover, real])[0] == real


def test_fairly_similar_songs_need_the_same_length():
    jealous = replace(track("Frankie Miller", "Jealous Guy"), duration_s=279)
    with_you = replace(track("Enrique Iglesias", "Be With You"), duration_s=220)
    assert best_track("FRANKIE MILLER", "JEALOUSY", [jealous], 248) is None
    assert best_track("ENRIQUE IGLESIAS", "Be With U", [with_you], 218)[0] == with_you
    assert best_track("ENRIQUE IGLESIAS", "Be With U", [with_you], 205)[0] == with_you
    assert best_track("ENRIQUE IGLESIAS", "Be With U", [with_you], 204) is None
    assert best_track("ENRIQUE IGLESIAS", "Be With U", [with_you]) is None  # unknown length
    # The length does not matter if the names are the same.
    assert best_track("ENRIQUE IGLESIAS", "Be With You", [with_you], 60)[0] == with_you


def test_the_most_similar_track_wins():
    tribute, real = track("Lez Zeppelin", "Immigrant Song"), track("Led Zeppelin", "Immigrant Song")
    assert best_track("LED ZEPPELIN", "THE IMMIGRANT SONG", [tribute, real])[0] == real
    live = track("Led Zeppelin", "Immigrant Song - Live")
    assert best_track("LED ZEPPELIN", "IMMIGRANT SONG", [real, live])[0] == real


def test_the_length_comes_from_the_radio(db):
    song_id = add(db, "ENRIQUE IGLESIAS", "Be With U")
    with db.connect() as conn:
        assert matching.radio_length(conn, song_id) is None
        conn.executemany(
            """INSERT INTO plays (station_id, radio_name_id, started_at, local_date, local_hour,
                duration_s) VALUES (1, 1, ?, '2026-12-29', 1, ?)""",
            [(1, 218), (2, 219), (3, 20), (4, None)],
        )
        assert matching.radio_length(conn, song_id) == 218
    answer = replace(track("Enrique Iglesias", "Be With You"), duration_s=220)
    new_matcher(db, FakeSpotify([[answer], []])).match_next()
    assert songs(db)[0]["match_status"] == "matched"


def test_match_on_the_second_search(db):
    add(db, "ГРАФА", "УТРЕ ОТНОВО")
    spotify = FakeSpotify([[], [track("Grafa", "Утре отново", "BGA0P2200001")]])
    matcher = new_matcher(db, spotify)
    assert matcher.match_next() == 0
    assert matcher.match_next() is None
    [song] = songs(db)
    assert (song["artist"], song["title"], song["isrc"]) == ("Grafa", "Утре отново", "BGA0P2200001")
    assert song["match_status"] == "matched"
    assert len(spotify.searches) == 2


def test_unmatched_is_retried_after_a_month(db, monkeypatch):
    add(db, "КИОРА", "ВЯРВАМ В ТЕБ")
    spotify = FakeSpotify()
    matcher = new_matcher(db, spotify)
    assert matcher.match_next() == 0
    assert songs(db)[0]["match_status"] == "unmatched"
    assert matcher.match_next() is None
    later = matching.now_ms() + 31 * 24 * matching.HOUR
    monkeypatch.setattr(matching, "now_ms", lambda: later)
    assert matcher.match_next() == 0
    assert len(spotify.searches) == 4


@pytest.mark.parametrize(
    ("error", "wait", "until"),
    [
        (RateLimited(42), 42, 42),
        (RateLimited(70_000), 0, 70_000),  # it goes on with Deezer
        (KeysRejected("wrong keys"), 0, matching.RETRY_KEYS_SECONDS),
        (SpotifyError("down"), matching.RETRY_ERROR_SECONDS, 0),
    ],
)
def test_errors_keep_the_song_in_the_queue(db, clock, error, wait, until):
    add(db, "QUEEN", "INNUENDO")
    matcher = new_matcher(db, FakeSpotify([error, [track("Queen", "Innuendo")]]))
    assert matcher.match_next() == wait
    assert songs(db)[0]["match_status"] == "pending"
    assert (matcher.error == "wrong keys") == isinstance(error, KeysRejected)
    assert matcher.spotify_wait == until
    clock(until)
    assert matcher.match_next() == 0
    assert matcher.error is None
    assert songs(db)[0]["match_status"] == "matched"


@pytest.mark.parametrize(
    "second",
    [
        track("Robi", "Two Children", "ISRC1"),  # the same ISRC
        track("Other", "Name", "ISRC2", id="T1"),  # the same track
        track("Robi, Guest", "Две Деца - Remastered", "ISRC2"),  # the same artist and title
    ],
)
def test_spellings_are_merged(db, second):
    first_id, second_id = add(db, "РОБИ", "ДВЕ ДЕЦА"), add(db, "ROBI", "DVETE DECA")
    with db.connect() as conn:
        conn.execute("UPDATE songs SET favorited_at = 5 WHERE id = ?", (second_id,))
    with db.transaction() as conn:
        apply_track(conn, first_id, track("Robi", "Две Деца", "ISRC1", id="T1"), "matched", 1)
        assert apply_track(conn, second_id, second, "matched", 1) == first_id
    [song] = songs(db)
    assert song["title"] == "Две Деца"
    assert song["favorited_at"] == 5
    with db.connect() as conn:
        names = conn.execute("SELECT song_id FROM radio_names").fetchall()
    assert [row[0] for row in names] == [first_id, first_id]


def test_different_songs_are_not_merged(db):
    first, second = add(db, "QUEEN", "INNUENDO"), add(db, "QUEEN", "RADIO GA GA")
    with db.transaction() as conn:
        apply_track(conn, first, track("Queen", "Innuendo"), "matched")
        apply_track(conn, second, track("Queen", "Radio Ga Ga"), "matched")
    assert len(songs(db)) == 2  # both without an ISRC


def test_a_manual_link_is_never_overwritten(db):
    song_id = add(db, "QUEEN", "INNUENDO")

    class Slow(FakeSpotify):
        def search(self, text):
            with db.transaction() as conn:
                apply_track(conn, song_id, track("Right", "Song"), "manual")
            return [track("Queen", "Innuendo")]

    assert new_matcher(db, Slow()).match_next() == 0
    assert songs(db)[0]["artist"] == "Right"
    assert new_matcher(db, FakeSpotify()).match_next() is None


def test_alias(db):
    add(db, "ЕЛ ЗЕТ", "КЪСНО Е")
    with db.connect() as conn:
        conn.execute("INSERT INTO artist_aliases VALUES ('elzet', 'ЕЛ ЗЕТ', 'LZ')")
    spotify = FakeSpotify([[track("LZ", "Късно е", "BGA262028403")]])
    new_matcher(db, spotify).match_next()
    assert spotify.searches == ["LZ КЪСНО Е"]
    assert songs(db)[0]["isrc"] == "BGA262028403"


def test_thread(db):
    import time

    spotify = FakeSpotify([[track("Queen", "Innuendo")]])
    matcher = new_matcher(db, spotify)
    matcher.start()
    add(db, "QUEEN", "INNUENDO")
    matcher.notify()
    for _ in range(100):
        if songs(db)[0]["match_status"] == "matched":
            break
        time.sleep(0.05)
    matcher.stop()
    assert not matcher._thread.is_alive()
    assert songs(db)[0]["match_status"] == "matched"


def test_status_without_keys(client, db):
    add(db, "QUEEN", "INNUENDO")
    assert client.get("/api/status").json()["spotify"] == {
        "configured": False,
        "available": False,
        "error": None,
        "pending": 1,
    }


def test_a_failing_song_does_not_block_the_others(db, monkeypatch, caplog):
    add(db, "BROKEN", "ONE")
    add(db, "QUEEN", "INNUENDO")

    class Broken(FakeSpotify):
        def search(self, text):
            self.searches.append(text)
            if "BROKEN" in text:
                raise TypeError("odd answer")
            return [track("Queen", "Innuendo")]

    matcher = new_matcher(db, Broken())
    now = matching.now_ms()
    monkeypatch.setattr(matching, "now_ms", lambda: now)
    assert matcher.match_next() == 0
    assert matcher.match_next() == 0
    assert matcher.match_next() is None
    broken, queen = songs(db)
    assert (broken["match_status"], queen["match_status"]) == ("pending", "matched")

    def state(song):
        with db.connect() as conn:
            return queries.one_song(conn, song["id"])["state"]

    assert state(broken) == "error"
    assert matcher.error is None
    assert len(caplog.records) == 1

    for wait, status in ((matching.HOUR, "pending"), (24 * matching.HOUR, "unmatched")):
        now += wait - 1
        assert matcher.match_next() is None
        now += 1
        assert matcher.match_next() == 0
        assert songs(db)[0]["match_status"] == status
    assert songs(db)[0]["next_lookup_at"] == now + matching.RETRY_UNMATCHED
    assert matcher.match_next() is None
    assert state(broken) == "failed"

    # A month later, it gets three attempts again. It stays failed until there is an answer.
    for wait in (matching.RETRY_UNMATCHED, matching.HOUR, 24 * matching.HOUR):
        now += wait
        assert matcher.match_next() == 0
        assert state(broken) == "failed"
    assert songs(db)[0]["next_lookup_at"] == now + matching.RETRY_UNMATCHED
    now += matching.RETRY_UNMATCHED
    matcher.spotify = FakeSpotify()
    assert matcher.match_next() == 0
    assert state(broken) == "review"


def test_outages_are_not_failed_attempts(db):
    add(db, "QUEEN", "INNUENDO")
    matcher = new_matcher(db, FakeSpotify([SpotifyError("down")] * 5 + [KeysRejected("no")] * 5))
    for _ in range(10):
        matcher.match_next()
    assert (songs(db)[0]["match_status"], songs(db)[0]["failed_lookups"]) == ("pending", 0)


def test_the_queue_survives_a_restart(db):
    add(db, "QUEEN", "INNUENDO")
    assert new_matcher(db, FakeSpotify([RateLimited(60)])).match_next() == 60
    # A new app continues with the same song, and then the queue is empty.
    restarted = new_matcher(db, FakeSpotify([[track("Queen", "Innuendo")]]))
    assert restarted.match_next() == 0
    assert restarted.match_next() is None
    with db.connect() as conn:
        assert queries.pending_songs(conn) == 0
