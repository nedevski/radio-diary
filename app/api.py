"""The JSON API behind the pages."""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import queries, stats
from app.config import Settings
from app.db import Database
from app.matching import Matcher

Cursor = Annotated[str | None, Query(pattern=r"^[0-9]{1,15}_[0-9]{1,15}$")]
Limit = Annotated[int, Query(ge=1, le=100)]


def parse_cursor(cursor: str | None) -> tuple[int, int] | None:
    if cursor is None:
        return None
    started_at, play_id = cursor.split("_")
    return int(started_at), int(play_id)


def create_api(settings: Settings, db: Database, matcher: Matcher) -> APIRouter:
    api = APIRouter(prefix="/api")

    def today() -> date:
        return datetime.now(settings.timezone).date()

    def check_station(conn, station_id: int | None) -> None:
        if station_id is not None and not any(
            station["id"] == station_id for station in queries.stations(conn)
        ):
            raise HTTPException(404, "This station does not exist")

    @api.get("/status")
    def status() -> dict:
        """What every page needs."""
        with db.connect() as conn:
            return {
                "today": today().isoformat(),
                "timezone": settings.timezone.key,
                "stations": queries.stations(conn),
                "last_sync": queries.last_sync(conn),
                "sync_problems": queries.sync_problems(conn),
                "spotify": {
                    "configured": matcher.spotify.configured,
                    "error": matcher.error,
                    "pending": queries.pending_songs(conn),
                },
            }

    @api.get("/plays")
    def plays(
        station: int | None = None,
        day: date | None = None,
        before: Cursor = None,
        limit: Limit = 100,
    ) -> dict:
        with db.connect() as conn:
            check_station(conn, station)
            return queries.plays(
                conn,
                station_id=station,
                day=day.isoformat() if day else None,
                before=parse_cursor(before),
                limit=limit,
            )

    @api.get("/dashboard")
    def dashboard(station: int) -> dict:
        now = today()
        starts = {"month": now.replace(day=1), "year": now.replace(month=1, day=1)}
        with db.connect() as conn:
            check_station(conn, station)
            return {
                "recent": queries.plays(conn, station_id=station, limit=10)["plays"],
                "top": {
                    "month": stats.top_songs(conn, station, starts["month"]),
                    "year": stats.top_songs(conn, station, starts["year"]),
                    "lifetime": stats.top_songs(conn, station),
                },
            }

    return api
