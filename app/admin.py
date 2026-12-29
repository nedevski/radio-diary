"""The JSON API behind the admin page."""

import sqlite3
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from app import debug, matching, queries, suggestions
from app.config import MOUNT_PATTERN
from app.db import Database
from app.deezer import DeezerClient, DeezerError
from app.feed import FeedError
from app.matching import Matcher
from app.spotify import SpotifyError
from app.sync import HOUR, Syncer, now_ms
from app.text import clean

MAX_NAME = 60
HEALTH_DAYS = 30
UNMATCHED_SONGS = 25
TEST_SONGS = 5

# Larger numbers do not fit in the database.
Id = Annotated[int, Field(ge=1, le=999_999_999_999_999)]


class Mount(BaseModel):
    mount: str


class NewStation(Mount):
    name: str
    spotify_lookups: bool


class Station(NewStation):
    active: bool


class Order(BaseModel):
    ids: list[int]


class TrackChoice(BaseModel):
    """A song on Spotify or on Deezer."""

    spotify_id: Annotated[str | None, Field(pattern=r"^[A-Za-z0-9]{22}$")] = None
    deezer_id: Id | None = None

    @model_validator(mode="after")
    def one_service(self) -> Self:
        if (self.spotify_id is None) == (self.deezer_id is None):
            raise ValueError("Choose one song")
        return self


class Alias(BaseModel):
    radio_artist: str
    search_artist: str


def check_mount(mount: str) -> str:
    mount = mount.strip()
    if not MOUNT_PATTERN.fullmatch(mount):
        raise HTTPException(422, "The mount should look like RADIO_1AAC_L")
    return mount


def check_name(name: str) -> str:
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise HTTPException(422, f"The name should have 1 to {MAX_NAME} characters")
    return name


def find_mount(conn: sqlite3.Connection, mount: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, name, deleted_at FROM stations WHERE mount = ?", (mount,)
    ).fetchone()


def create_admin_api(
    db: Database,
    syncer: Syncer,
    matcher: Matcher,
    deezer: DeezerClient,
    recent: debug.RecentLog,
) -> APIRouter:
    api = APIRouter(prefix="/api/admin")

    @api.post("/stations/test")
    def test_station(station: Mount) -> dict:
        """The latest songs in a feed. Saves nothing."""
        try:
            entries = syncer.fetch(check_mount(station.mount))
        except FeedError as error:
            raise HTTPException(422, f"This does not work: {error}") from error
        songs = []
        for entry in entries:  # oldest first, and the feed repeats entries
            if not songs or (songs[-1]["artist"], songs[-1]["title"]) != (
                entry.artist,
                entry.title,
            ):
                songs.append(
                    {"started_at": entry.started_at, "artist": entry.artist, "title": entry.title}
                )
        return {"songs": songs[: -TEST_SONGS - 1 : -1]}

    @api.post("/stations")
    def add_station(station: NewStation) -> dict:
        """Add a station, or restore a deleted one with its history."""
        name, mount = check_name(station.name), check_mount(station.mount)
        with db.transaction() as conn:
            existing = find_mount(conn, mount)
            if existing and existing["deleted_at"] is None:
                raise HTTPException(409, f"{existing['name']} already uses this mount")
            conn.execute(
                """INSERT INTO stations (name, mount, spotify_lookups, sort_order)
                VALUES (?, ?, ?, (SELECT coalesce(max(sort_order), 0) + 1 FROM stations))
                ON CONFLICT (mount) DO UPDATE SET name = excluded.name,
                    spotify_lookups = excluded.spotify_lookups,
                    sort_order = excluded.sort_order, active = 1, deleted_at = NULL""",
                (name, mount, station.spotify_lookups),
            )
        syncer.sync_soon()
        matcher.notify()
        return {"restored": existing is not None}

    @api.put("/stations/order")
    def order_stations(order: Order) -> dict:
        with db.transaction() as conn:
            if sorted(order.ids) != sorted(station["id"] for station in queries.stations(conn)):
                raise HTTPException(409, "The stations have changed. Reload the page.")
            conn.executemany(
                "UPDATE stations SET sort_order = ? WHERE id = ?",
                [(number, station_id) for number, station_id in enumerate(order.ids, 1)],
            )
        return {}

    @api.put("/stations/{station_id}")
    def edit_station(station_id: Id, station: Station) -> dict:
        name, mount = check_name(station.name), check_mount(station.mount)
        with db.transaction() as conn:
            existing = find_mount(conn, mount)
            if existing and existing["id"] != station_id:
                raise HTTPException(
                    409,
                    f"{existing['name']} already uses this mount"
                    if existing["deleted_at"] is None
                    else "A deleted station has this mount. Add it as a new station to restore it.",
                )
            changed = conn.execute(
                """UPDATE stations SET name = ?, mount = ?, active = ?, spotify_lookups = ?
                WHERE id = ? AND deleted_at IS NULL""",
                (name, mount, station.active, station.spotify_lookups, station_id),
            ).rowcount
            if not changed:
                raise HTTPException(404, "This station does not exist")
        if station.active:
            syncer.sync_soon()
        matcher.notify()
        return {}

    @api.delete("/stations/{station_id}")
    def delete_station(station_id: Id) -> dict:
        """Hide a station and stop syncing it. Its history is kept."""
        with db.transaction() as conn:
            deleted = conn.execute(
                "UPDATE stations SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                (now_ms(), station_id),
            ).rowcount
            if not deleted:
                raise HTTPException(404, "This station does not exist")
        return {}

    @api.get("/health")
    def health() -> dict:
        with db.connect() as conn:
            since = now_ms() - HEALTH_DAYS * 24 * HOUR
            return {"days": HEALTH_DAYS, "stations": queries.station_health(conn, since)}

    @api.get("/debug")
    def debug_report() -> dict:
        return debug.report(db, matcher, syncer, recent)

    @api.get("/unmatched")
    def unmatched(
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        hide: Annotated[str, Query(pattern=r"^([0-9]{1,15}(,[0-9]{1,15})*)?$")] = "",
    ) -> dict:
        """A page of songs to match by hand. "hide" has the stations to leave out: "1,2"."""
        # Without working keys, no song would ever get past pending.
        waiting = not matcher.spotify.configured or matcher.error is not None
        with db.connect() as conn:
            return queries.unmatched_songs(
                conn,
                UNMATCHED_SONGS,
                offset,
                hidden={int(station) for station in hide.split(",") if station},
                pending=waiting,
            )

    def radio_name(conn: sqlite3.Connection, name_id: int) -> sqlite3.Row:
        name = conn.execute(
            "SELECT artist_raw AS artist, title_raw AS title FROM radio_names WHERE id = ?",
            (name_id,),
        ).fetchone()
        if name is None:
            raise HTTPException(404, "This name does not exist")
        return name

    @api.get("/names/{name_id}/suggestions")
    def suggest(name_id: Id, q: Annotated[str, Query(max_length=300)] = "") -> dict:
        """Tracks that a radio name could be. "q" is another text to search for, or a link."""
        text = q.strip()
        with db.connect() as conn:
            name = radio_name(conn, name_id)
            artist = matching.alias_for(conn, name["artist"]) or name["artist"]
        tracks, problems = suggestions.suggest(matcher.spotify, deezer, artist, name["title"], text)
        return {
            "search": text or matching.search_texts(artist, name["title"])[0],
            "suggestions": [
                {
                    "spotify_id": track.id,
                    "deezer_id": track.deezer_id,
                    "artist": ", ".join(track.artists),
                    "title": track.title,
                    "album": track.album,
                    "year": track.year,
                    "duration_s": track.duration_s,
                    "isrc": track.isrc,
                    "cover_url": track.cover_url,
                }
                for track in tracks
            ],
            "problems": problems,
        }

    @api.put("/names/{name_id}/track")
    def link_name(name_id: Id, choice: TrackChoice) -> dict:
        """Set the right track for a radio name."""
        with db.connect() as conn:
            radio_name(conn, name_id)
        try:
            if choice.spotify_id is not None:
                track = matcher.spotify.track(choice.spotify_id)
            elif track := deezer.track(choice.deezer_id):
                track = suggestions.prefer_spotify(matcher.spotify, track)
        except (SpotifyError, DeezerError) as error:
            raise HTTPException(503, f"Not saved: {error}") from error
        if track is None:
            raise HTTPException(422, "This song is no longer available. Choose another one.")
        with db.transaction() as conn:
            return {"song_id": matching.link_by_hand(conn, name_id, track)}

    @api.delete("/names/{name_id}/track")
    def unlink_name(name_id: Id) -> dict:
        with db.transaction() as conn:
            radio_name(conn, name_id)
            return {"song_id": matching.unlink(conn, name_id)}

    @api.get("/aliases")
    def aliases() -> dict:
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM artist_aliases ORDER BY radio_artist").fetchall()
        return {"aliases": [dict(row) for row in rows]}

    @api.post("/aliases")
    def add_alias(alias: Alias) -> dict:
        radio_artist, search_artist = alias.radio_artist.strip(), alias.search_artist.strip()
        if not clean(radio_artist) or not clean(search_artist):
            raise HTTPException(422, "Fill in both names")
        with db.transaction() as conn:
            again = matching.save_alias(conn, radio_artist, search_artist)
        matcher.notify()
        return {"looked_up_again": again}

    @api.delete("/aliases")
    def delete_alias(artist_key: str) -> dict:
        with db.connect() as conn:
            conn.execute("DELETE FROM artist_aliases WHERE artist_key = ?", (artist_key,))
        return {}

    return api
