"""The web app: pages, login and health check."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.access import Access
from app.admin import create_admin_api
from app.api import create_api
from app.auth import COOKIE, SESSION_SECONDS, Auth, safe_next
from app.config import Settings
from app.db import Database
from app.deezer import DeezerClient
from app.limits import Limiter
from app.matching import Matcher
from app.spotify import SpotifyClient
from app.sync import Syncer, seed_stations

log = logging.getLogger(__name__)

HERE = Path(__file__).parent
# Address: (script, title)
PAGES = {
    "/": ("dashboard", "Stations"),
    "/plays": ("plays", "Songs"),
    "/stats": ("stats", "Stats"),
    "/song": ("song", "Song"),
    "/favourites": ("favourites", "Favourites"),
    "/match": ("match", "Match songs"),
    "/admin": ("admin", "Admin"),
}
SECURITY_HEADERS = {
    # Song names come from other services, so scripts may only come from this app.
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: https://i.scdn.co https://*.dzcdn.net; "
        "style-src 'self' 'unsafe-inline'; frame-src https://open.spotify.com; "
        "frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Robots-Tag": "noindex, nofollow",
}
# Wrong passwords per visitor. Others, and an owner who is logged in, are not affected.
LOGIN_ATTEMPTS = 10
LOGIN_PERIOD = 15 * 60


def page(file: str, **values: str) -> Callable[[], HTMLResponse]:
    """An endpoint without parameters that serves one fixed page."""
    template = Template((HERE / "pages" / file).read_text(encoding="utf-8"))
    html = template.substitute(values)
    return lambda: HTMLResponse(html)


def create_app(settings: Settings) -> FastAPI:
    db = Database(settings.data_dir)
    db.migrate()
    seed_stations(db, settings.stations)
    auth = Auth(settings, db)
    access = Access(settings, auth)
    attempts = Limiter(LOGIN_ATTEMPTS, LOGIN_PERIOD)
    spotify = SpotifyClient(settings.spotify_client_id, settings.spotify_client_secret)
    matcher = Matcher(db, spotify)
    deezer = DeezerClient()
    syncer = Syncer(settings, db, on_new_plays=matcher.notify)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        syncer.start()
        matcher.start()
        yield
        await asyncio.to_thread(syncer.stop)
        await asyncio.to_thread(matcher.stop)

    app = FastAPI(
        title="Radio song listener",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.syncer = syncer
    app.state.matcher = matcher
    app.state.deezer = deezer

    @app.middleware("http")
    async def control_access(request: Request, call_next) -> Response:
        response = await access.handle(request, call_next)
        response.headers.update(SECURITY_HEADERS)
        # Always check for a newer version, so an update never mixes old and new files.
        # Answers depend on the login, so a proxy or CDN may only keep the static files.
        static = request.scope["path"].startswith("/static/")
        response.headers.setdefault("Cache-Control", "no-cache" if static else "private, no-cache")
        return response

    @app.get("/health")
    def health() -> JSONResponse:
        healthy = syncer.is_healthy()
        status = "ok" if healthy else "no successful sync"
        return JSONResponse({"status": status}, status_code=200 if healthy else 503)

    @app.post("/login")
    async def login(request: Request) -> Response:
        form = parse_qs((await request.body()).decode("utf-8", "replace"))
        username, password, target = (
            form.get(name, [""])[0] for name in ("username", "password", "next")
        )
        who = access.visitor(request)
        # Counted before the answer is known, so many attempts at once do not help.
        if not attempts.allow(who):
            log.warning("Too many failed logins from %s", who)
            return RedirectResponse(f"login?failed=wait&next={quote(target, safe='')}", 303)
        if not auth.check_login(username, password):
            log.warning("Failed login from %s", who)
            await asyncio.sleep(1)  # slows down guessing
            return RedirectResponse(f"login?failed=1&next={quote(target, safe='')}", 303)
        attempts.forget(who)
        response = RedirectResponse(safe_next(target), 303)
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        response.set_cookie(
            COOKIE,
            auth.create_session(),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="lax",
            secure=proto.split(",")[0].strip() == "https",
        )
        return response

    @app.post("/logout")
    def logout(request: Request) -> Response:
        auth.end_session(request.cookies.get(COOKIE))
        response = RedirectResponse("./" if settings.public_access else "login", 303)
        response.delete_cookie(COOKIE)
        return response

    app.include_router(create_api(settings, db, matcher))
    app.include_router(create_admin_api(db, syncer, matcher, deezer))
    app.add_api_route("/login", page("login.html"))
    for path, (script, title) in PAGES.items():
        app.add_api_route(path, page("page.html", script=script, title=title))

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    return app
