"""The JSON API behind the admin page."""

import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import queries
from app.config import MOUNT_PATTERN
from app.db import Database
from app.feed import FeedError
from app.sync import Syncer, now_ms

MAX_NAME = 60
TEST_SONGS = 5


class Mount(BaseModel):
    mount: str


class NewStation(Mount):
    name: str


class Station(NewStation):
    active: bool


class Order(BaseModel):
    ids: list[int]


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


def create_admin_api(db: Database, syncer: Syncer) -> APIRouter:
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
                """INSERT INTO stations (name, mount, sort_order)
                VALUES (?, ?, (SELECT coalesce(max(sort_order), 0) + 1 FROM stations))
                ON CONFLICT (mount) DO UPDATE SET name = excluded.name,
                    sort_order = excluded.sort_order, active = 1, deleted_at = NULL""",
                (name, mount),
            )
        syncer.sync_soon()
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
    def edit_station(station_id: int, station: Station) -> dict:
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
                """UPDATE stations SET name = ?, mount = ?, active = ?
                WHERE id = ? AND deleted_at IS NULL""",
                (name, mount, station.active, station_id),
            ).rowcount
            if not changed:
                raise HTTPException(404, "This station does not exist")
        if station.active:
            syncer.sync_soon()
        return {}

    @api.delete("/stations/{station_id}")
    def delete_station(station_id: int) -> dict:
        """Hide a station and stop syncing it. Its history is kept."""
        with db.transaction() as conn:
            deleted = conn.execute(
                "UPDATE stations SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                (now_ms(), station_id),
            ).rowcount
            if not deleted:
                raise HTTPException(404, "This station does not exist")
        return {}

    return api
