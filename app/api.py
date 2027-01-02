"""The JSON API behind the pages."""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app import queries, search, stats
from app.clock import now_ms
from app.config import Settings
from app.db import Database
from app.matcher import Matcher

RECENT = 16  # songs on the dashboard, about as high as the top 10 next to them

Cursor = Annotated[str | None, Query(pattern=r"^[0-9]{1,15}_[0-9]{1,15}$")]
Limit = Annotated[int, Query(ge=1, le=100)]
Text = Annotated[str, Query(min_length=1, max_length=100)]
Start = Annotated[date | None, Query(alias="from")]
End = Annotated[date | None, Query(alias="to")]
BucketSize = Literal["day", "week", "month"]
State = Literal[queries.STATES]

NO_SONG = "This song does not exist. It may have been merged with another spelling."


class Favourite(BaseModel):
    favourite: bool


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

    def check_song(conn, song_id: str | None) -> None:
        if song_id is not None and queries.one_song(conn, song_id) is None:
            raise HTTPException(404, NO_SONG)

    @api.get("/status")
    def status(request: Request) -> dict:
        """What every page needs. Visitors have no user and do not see problems."""
        with db.connect() as conn:
            shared = {
                "today": today().isoformat(),
                "timezone": settings.timezone.key,
                "user": None,
                "stations": queries.stations(conn),
                "last_sync": queries.last_sync(conn),
            }
            if not request.state.owner:
                return shared
            return shared | {
                "user": settings.username,
                "sync_problems": queries.sync_problems(conn),
                "spotify": {
                    "available": not matcher.spotify_wait,
                    "error": matcher.error,
                    "blocked_until": matcher.spotify.blocked_until,
                },
            }

    @api.get("/plays")
    def plays(
        request: Request,
        station: int | None = None,
        day: date | None = None,
        song: str | None = None,
        artist: Annotated[str | None, Query(max_length=300)] = None,
        q: Text | None = None,
        status: State | None = None,
        before: Cursor = None,
        limit: Limit = 100,
    ) -> dict:
        """Plays, newest first. Only the owner can filter by the status of the match.

        "chosen" is the name of the song or artist they are limited to.
        """
        if status is not None and not request.state.owner:
            raise HTTPException(403, "Log in to filter by status")
        with db.connect() as conn:
            check_station(conn, station)
            check_song(conn, song)
            found = queries.plays(
                conn,
                station_id=station,
                day=day.isoformat() if day else None,
                song_id=song,
                artist=artist,
                names=search.radio_names(conn, q) if q is not None else None,
                state=status,
                before=parse_cursor(before),
                limit=limit,
            )
            chosen = None
            if song is not None:
                chosen = "{artist} - {title}".format_map(queries.one_song(conn, song))
            elif artist is not None:
                chosen = queries.artist_name(conn, artist)
            return found | {"chosen": chosen}

    @api.get("/search")
    def suggestions(q: Text) -> dict:
        """A few artists and songs, while the name is being typed."""
        with db.connect() as conn:
            return search.suggestions(conn, q)

    @api.get("/dashboard")
    def dashboard(station: int | None = None) -> dict:
        """The latest and the most played songs, of one station or all of them."""
        now = today()
        starts = [now.replace(day=1), now.replace(month=1, day=1), date.min]
        with db.connect() as conn:
            check_station(conn, station)
            return {
                "recent": queries.plays(conn, station_id=station, limit=RECENT)["plays"],
                "top": dict(
                    zip(
                        ("month", "year", "lifetime"),
                        stats.top_songs_since(conn, station, starts),
                        strict=True,
                    )
                ),
            }

    def resolve_period(conn, station, start, end) -> stats.Period:
        """From the first play and until today, unless other days are given."""
        now = today()
        end = min(end or now, now)
        period = stats.Period(start or stats.data_start(conn, station) or end, end)
        if period.start > period.end:
            raise HTTPException(422, "The first day is after the last day or in the future")
        if period.start.year < 2000:
            raise HTTPException(422, "The first day is too long ago")
        return period

    @api.get("/stats")
    def get_stats(
        station: int | None = None,
        start: Start = None,
        end: End = None,
        bucket: BucketSize | None = None,
        song: str | None = None,
    ) -> dict:
        """The bars of the graph, for all songs or one."""
        with db.connect() as conn:
            check_station(conn, station)
            check_song(conn, song)
            period = resolve_period(conn, station, start, end)
            allowed = stats.allowed_buckets(period)
            size = bucket if bucket in allowed else stats.default_bucket(period)
            return period.as_json() | {
                "bucket": size,
                "allowed_buckets": allowed,
                "buckets": stats.buckets(
                    conn, station, period, size, today(), settings.timezone, song
                ),
            }

    @api.get("/stats/songs")
    def stats_songs(
        station: int | None = None,
        start: Start = None,
        end: End = None,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        limit: Limit = 20,
    ) -> dict:
        with db.connect() as conn:
            check_station(conn, station)
            period = resolve_period(conn, station, start, end)
            songs = stats.top_songs(
                conn, station, period.start, period.end, limit=limit + 1, offset=offset
            )
            return {"songs": songs[:limit], "next": offset + limit if len(songs) > limit else None}

    @api.get("/stats/details")
    def stats_details(
        station: int | None = None,
        start: Start = None,
        end: End = None,
    ) -> dict:
        with db.connect() as conn:
            check_station(conn, station)
            period = resolve_period(conn, station, start, end)
            totals, artists = stats.totals(conn, station, period)
            return {
                "totals": totals,
                "previous": stats.previous_totals(conn, station, period),
                "artists": artists,
                "new_songs": stats.new_songs(conn, station, period),
            }

    @api.get("/stats/music")
    def stats_music(start: Start = None, end: End = None) -> dict:
        """How much of the time each station played songs. This reads every play of the period, so
        it is not part of the details, which would have to wait for it."""
        with db.connect() as conn:
            period = resolve_period(conn, None, start, end)
            return {"music": stats.music_time(conn, period, settings.timezone)}

    @api.get("/songs/{song_id}")
    def song_details(song_id: str) -> dict:
        with db.connect() as conn:
            details = queries.song_details(conn, song_id)
            if details is None:
                raise HTTPException(404, NO_SONG)
            return details | {"heatmap": stats.heatmap(conn, song_id)}

    @api.put("/songs/{song_id}/favourite")
    def set_favourite(song_id: str, choice: Favourite) -> dict:
        with db.connect() as conn:
            if not queries.set_favourite(conn, song_id, now_ms() if choice.favourite else None):
                raise HTTPException(404, NO_SONG)
        return {"favourite": choice.favourite}

    @api.post("/songs/{song_id}/spotify")
    def add_spotify_link(song_id: str) -> dict:
        """The song, after looking up its Spotify ID if it is missing and Spotify can be used."""
        song_id = matcher.add_spotify_link(song_id)
        with db.connect() as conn:
            details = queries.song_details(conn, song_id)
        if details is None:
            raise HTTPException(404, NO_SONG)
        return {"song": details["song"], "available": not matcher.spotify_wait}

    @api.get("/favourites")
    def favourites() -> dict:
        with db.connect() as conn:
            return {"favourites": queries.favourites(conn)}

    return api
