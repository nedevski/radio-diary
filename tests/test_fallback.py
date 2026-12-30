"""Songs that are identified on Deezer while Spotify cannot be used, and their Spotify IDs."""

from dataclasses import replace

import pytest

from app import matcher as matcher_module
from app import queries
from app.links import apply_track
from app.matching import best_track
from app.spotify import RateLimited, SpotifyError
from app.text import other_version
from app.tracks import Track
from tests.helpers import FakeDeezer, FakeSpotify, add, new_matcher, songs, track

DAY = 24 * 3600


def deezer_track(artist, title, isrc, id=1, **details):
    return Track(None, (artist,), title, isrc, deezer_id=id, **details)


INNUENDO = deezer_track("Queen", "Innuendo", "GB1")


def save(db, song_id, found, status="matched", weak=False):
    with db.transaction() as conn:
        return apply_track(conn, song_id, found, status, 1, weak)


def play(db, name_id, times):
    with db.connect() as conn:
        conn.executemany(
            """INSERT INTO plays (station_id, radio_name_id, started_at, local_date, local_hour)
            VALUES (1, ?, ?, '2026-12-29', 1)""",
            [(name_id, name_id * 1000 + number) for number in range(times)],
        )


def pending(db, matcher):
    with db.connect() as conn:
        return matcher.pending_on_spotify(conn)


def test_deezer_is_used_while_spotify_is_blocked(db, clock):
    add(db, "QUEEN", "INNUENDO")
    add(db, "ГРАФА", "УТРЕ ОТНОВО.")
    add(db, "КИОРА", "ВЯРВАМ В ТЕБ")
    spotify = FakeSpotify([RateLimited(DAY)])
    deezer = FakeDeezer(
        {
            "QUEEN INNUENDO": [INNUENDO],
            "grafa утре отново": [deezer_track("Grafa", "Утре отново", "BG1", 2)],
        }
    )
    matcher = new_matcher(db, spotify, deezer)
    assert matcher.match_next() == 0  # blocked
    for _ in range(3):
        assert matcher.match_next() == matcher_module.DEEZER_SECONDS
    assert matcher.match_next() is None  # each song is looked up once
    assert len(spotify.searches) == 1
    queen, grafa, kiora = songs(db)
    assert (queen["isrc"], queen["deezer_id"], queen["spotify_id"]) == ("GB1", 1, None)
    assert (grafa["isrc"], grafa["match_status"]) == ("BG1", "matched")
    assert (kiora["match_status"], kiora["isrc"]) == ("pending", None)
    with db.connect() as conn:
        states = queries.song_counts(conn)["states"]
    assert (states["no_link"], states["waiting_spotify"]) == (2, 1)


def test_guests_come_from_the_full_track(db):
    add(db, "QUEEN", "INNUENDO")

    class WithGuests(FakeDeezer):
        def track(self, track_id):
            return replace(INNUENDO, artists=("Queen", "Guest"))

    spotify = FakeSpotify()
    spotify.configured = False
    new_matcher(db, spotify, WithGuests({"QUEEN INNUENDO": [INNUENDO]})).match_next()
    assert songs(db)[0]["artist"] == "Queen, Guest"


def test_deezer_is_used_if_spotify_stays_down(db):
    add(db, "QUEEN", "INNUENDO")
    deezer = FakeDeezer({"QUEEN INNUENDO": [INNUENDO]})
    matcher = new_matcher(db, FakeSpotify([SpotifyError("down")] * 3), deezer)
    waits = [matcher.match_next() for _ in range(4)]
    assert waits == [60, 60, 0, matcher_module.DEEZER_SECONDS]
    assert songs(db)[0]["deezer_id"] == 1


def test_order_when_spotify_is_back(db):
    rare, often = add(db, "RARE", "LINK"), add(db, "OFTEN", "LINK")
    weak = add(db, "WEAK", "SONG")
    add(db, "NEW", "SONG")
    save(db, rare, deezer_track("Rare", "Link", "I1", 1))
    save(db, often, deezer_track("Often", "Link", "I2", 2))
    save(db, weak, deezer_track("Weak", "Song (Live)", "I3", 3), weak=True)
    play(db, 1, 1)
    play(db, 2, 5)
    spotify = FakeSpotify(
        [
            [track("New", "Song", "I4")],
            [track("Weak", "Song", "I5")],
            [track("Often", "Link", "I2")],
            [track("Rare", "Link", "OTHER")],  # not the same recording
        ]
    )
    matcher = new_matcher(db, spotify)
    # At most 2 requests for the new song, 3 for the weak one, and 1 for each link
    assert pending(db, matcher) == {"songs": 4, "max_requests": 7}
    while matcher.match_next() is not None:
        pass
    # The one that was not found is only due again in a month.
    assert pending(db, matcher) == {"songs": 0, "max_requests": 0}
    assert spotify.searches == ["NEW SONG", "WEAK SONG", "isrc:I2", "isrc:I1"]
    found = {song["main_artist"]: song for song in songs(db)}
    assert (found["Weak"]["isrc"], found["Weak"]["title"], found["Weak"]["weak"]) == (
        "I5",
        "Song",
        0,
    )
    assert (found["Often"]["spotify_id"], found["Often"]["deezer_id"]) == ("Often-Link", 2)
    # It stays identified, and is tried again in a month.
    assert (found["Rare"]["spotify_id"], found["Rare"]["match_status"]) == (None, "matched")
    assert found["Rare"]["next_lookup_at"] > matcher_module.now_ms()


def test_a_weak_song_that_is_not_found_gets_its_link_by_isrc(db):
    song_id = add(db, "QUEEN", "INNUENDO")
    save(db, song_id, INNUENDO, weak=True)
    spotify = FakeSpotify([[], [track("Queen", "Innuendo", "GB1", "S1")]])
    matcher = new_matcher(db, spotify)
    assert matcher.match_next() == 0
    assert matcher.match_next() is None
    assert spotify.searches == ["QUEEN INNUENDO", "isrc:GB1"]
    # It is the same track, so it still has to be checked.
    assert (songs(db)[0]["spotify_id"], songs(db)[0]["weak"]) == ("S1", 1)


def test_a_weak_song_that_is_not_on_spotify_stays_weak(db):
    save(db, add(db, "QUEEN", "INNUENDO"), INNUENDO, weak=True)
    matcher = new_matcher(db, FakeSpotify([[], []]))
    assert matcher.match_next() == 0
    assert matcher.match_next() is None
    [song] = songs(db)
    assert (song["spotify_id"], song["weak"], song["match_status"]) == (None, 1, "matched")
    assert song["next_lookup_at"] > matcher_module.now_ms()


def test_a_better_match_replaces_a_weak_one_when_merging(db):
    first, second = add(db, "QUEEN", "INNUENDO"), add(db, "QUEEN", "INUENDO")
    save(db, first, replace(INNUENDO, title="Innuendo (Live)", isrc="LIVE"), weak=True)
    assert save(db, second, track("Queen", "Innuendo", "GB1", "S1")) == first
    [song] = songs(db)
    assert (song["title"], song["isrc"], song["spotify_id"]) == ("Innuendo", "GB1", "S1")
    assert song["weak"] == 0


def test_the_cover_of_spotify_replaces_the_one_of_deezer(db):
    first, second, third = (add(db, name, "INNUENDO") for name in ("QUEEN", "Q", "KUIN"))
    assert len({first, second, third}) == 3
    on_deezer = replace(INNUENDO, cover_url="deezer")
    on_spotify = replace(track("Queen", "Innuendo", "GB1", "S1"), cover_url="spotify")
    save(db, first, on_deezer)
    assert save(db, second, on_spotify) == first  # merged
    assert songs(db)[0]["cover_url"] == "spotify"
    assert save(db, third, on_deezer) == first
    assert [song["cover_url"] for song in songs(db)] == ["spotify"]


def test_opening_a_song_adds_its_link(client, db):
    song_id = add(db, "QUEEN", "INNUENDO")
    save(db, song_id, INNUENDO, "manual")
    spotify = FakeSpotify([[track("Queen", "Innuendo", "GB1", "S1")]])
    client.app.state.matcher.spotify = spotify
    for _ in range(2):  # the second time, it is known
        answer = client.post(f"/api/songs/{song_id}/spotify").json()
        assert (answer["song"]["spotify_id"], answer["available"]) == ("S1", True)
    assert spotify.searches == ["isrc:GB1"]
    assert songs(db)[0]["match_status"] == "manual"
    assert client.post("/api/songs/unknown/spotify").status_code == 404


def test_opening_a_song_that_turns_out_to_be_another(client, db):
    first, second = add(db, "QUEEN", "INNUENDO"), add(db, "QN", "INN")
    save(db, first, track("Queen", "Innuendo", "GB0", "S1"))
    save(db, second, deezer_track("Q", "I", "GB1"))
    client.app.state.matcher.spotify = FakeSpotify([[track("Queen", "Innuendo", "GB1", "S1")]])
    answer = client.post(f"/api/songs/{second}/spotify").json()
    assert (answer["song"]["id"], len(songs(db))) == (first, 1)


def test_opening_a_song_that_is_not_on_spotify(client, db):
    song_id = add(db, "QUEEN", "INNUENDO")
    save(db, song_id, INNUENDO)
    spotify = FakeSpotify()
    client.app.state.matcher.spotify = spotify
    assert client.get(f"/api/songs/{song_id}").json()["song"]["not_on_spotify"] is False
    for _ in range(2):
        answer = client.post(f"/api/songs/{song_id}/spotify").json()
        assert answer["song"]["not_on_spotify"] is True
    assert len(spotify.searches) == 1


def test_opening_a_song_while_spotify_is_blocked(client, db):
    song_id = add(db, "QUEEN", "INNUENDO")
    save(db, song_id, INNUENDO)
    spotify = FakeSpotify([RateLimited(DAY)])
    client.app.state.matcher.spotify = spotify
    for _ in range(2):
        answer = client.post(f"/api/songs/{song_id}/spotify").json()
        assert (answer["song"]["spotify_id"], answer["available"]) == (None, False)
        assert answer["song"]["not_on_spotify"] is False
    assert len(spotify.searches) == 1
    assert client.get("/api/status").json()["spotify"]["available"] is False


def test_visitors_never_look_up_a_link(anonymous, db):
    song_id = add(db, "QUEEN", "INNUENDO")
    save(db, song_id, INNUENDO)
    assert anonymous.post(f"/api/songs/{song_id}/spotify").status_code == 401


def test_the_usual_version_wins():
    live = deezer_track("Queen", "Innuendo (Live)", "L", duration_s=390)
    long = deezer_track("Queen", "Innuendo", "X", duration_s=500)
    usual = deezer_track("Queen", "Innuendo (2011 Remaster)", "U", duration_s=391)
    found = best_track("QUEEN", "INNUENDO", [live, long, usual], 385)
    assert (found.track, found.weak) == (usual, False)
    assert best_track("QUEEN", "INNUENDO", [live], 385).weak
    assert best_track("QUEEN", "INNUENDO", [long], 385).weak
    assert not best_track("QUEEN", "INNUENDO (LIVE)", [live], 385).weak
    # Another version of the right song is still better than a similar song.
    tribute = deezer_track("Quin", "Innuendo", "Q", duration_s=390)
    assert best_track("QUEEN", "INNUENDO", [tribute, live], 385).track == live


@pytest.mark.parametrize(
    ("radio", "title", "album", "other"),
    [
        ("YMCA", "YMCA (Live)", None, True),
        ("SAMBA", "Samba (feat. Dony)", None, False),
        ("TAKE IT", "Take It (Radio Edit)", None, False),
        ("TAKE IT", "Take It (Minimal Dub Mix)", None, True),
        ("WAVES", "Waves (Robin Schulz Radio Edit)", None, True),
        ("WAVES (ROBIN SCHULZ RADIO EDIT)", "Waves (Robin Schulz Radio Edit)", None, False),
        ("HEROES", "Heroes - 2017 Remaster", None, False),
        ("HEROES", "Heroes - Live", None, True),
        ("ФОЙЕРВЕРК", "Фойерверк", "Live", True),
        ("LIVE FOREVER", "Live Forever", "Live Forever", False),
        ("LIVE AND LET DIE", "Live and Let Die", "Greatest Hits", False),
    ],
)
def test_other_version(radio, title, album, other):
    assert other_version(radio, title, album) is other
