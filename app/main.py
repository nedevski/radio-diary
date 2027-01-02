"""The web app: pages, login and health check."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.access import Access
from app.admin import create_admin_api
from app.api import create_api
from app.auth import COOKIE, SESSION_SECONDS, Auth, safe_next
from app.config import Settings
from app.db import Database
from app.deezer import DeezerClient
from app.feed import Entry, fetch
from app.language import COOKIE as LANGUAGE_COOKIE
from app.language import COOKIE_SECONDS, chosen, language
from app.limits import LoginLock
from app.matcher import Matcher
from app.pages import render, root, template, tracker
from app.report import RecentLog
from app.spotify import SpotifyClient
from app.sync import Syncer, seed_stations
from app.usage import RADIO, count_request

log = logging.getLogger(__name__)

HERE = Path(__file__).parent
# Address: (script, title)
PAGES = {
    "/": ("dashboard", "Now playing"),
    "/station/{station_id:int}": ("dashboard", "Now playing"),
    "/plays": ("plays", "History"),
    "/stats": ("stats", "Stats"),
    "/song/{song_id}": ("song", "Song"),
    "/song": ("song", "Song"),  # old addresses, /song?id=…
    "/favourites": ("favourites", "Favourites"),
    "/match": ("match", "Match songs"),
    "/admin": ("admin", "Admin"),
}
# Song names come from other services, so scripts may only come from this app, and from Umami.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: https://i.scdn.co https://*.dzcdn.net; "
    "style-src 'self' 'unsafe-inline'; frame-src https://open.spotify.com; "
    "frame-ancestors 'self'; base-uri 'self'; form-action 'self'"
)
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Robots-Tag": "noindex, nofollow",
}
# Wrong logins in a row, from anyone, and how long nobody can log in after that.
WRONG_LOGINS = 5
LOCK_SECONDS = 30 * 60


def security_headers(umami_script_url: str) -> dict[str, str]:
    policy = CONTENT_SECURITY_POLICY
    if umami_script_url:
        url = urlsplit(umami_script_url)
        umami = f"{url.scheme}://{url.netloc}"
        policy += f"; script-src 'self' {umami}; connect-src 'self' {umami}"
    return {"Content-Security-Policy": policy, **SECURITY_HEADERS}


def is_https(request: Request) -> bool:
    """Whether the browser uses HTTPS, also if a proxy does not use it to reach the app."""
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto.split(",")[0].strip() == "https"


def change_language(request: Request, lang: str) -> Response:
    """Remember the language, and go back to the same address without it."""
    path = request.scope["path"]
    values = [item for item in request.query_params.multi_items() if item[0] != LANGUAGE_COOKIE]
    address = root(path) + quote(path.lstrip("/"))
    response = RedirectResponse(address + (f"?{urlencode(values)}" if values else ""), 303)
    response.set_cookie(
        LANGUAGE_COOKIE,
        lang,
        max_age=COOKIE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_https(request),
    )
    return response


def page(script: str, title: str, domain: str, tracking: str) -> Callable[[Request], HTMLResponse]:
    """An endpoint without parameters that serves one page."""
    scripts = ("layout", f"pages/{script}")

    def endpoint(request: Request) -> HTMLResponse:
        # Only visitors are counted, not the owner.
        counted = "" if request.state.owner else tracking
        content = render(
            title,
            path=request.scope["path"],
            lang=language(request),
            scripts=scripts,
            domain=domain,
            tracking=counted,
        )
        return HTMLResponse(content)

    return endpoint


def create_app(settings: Settings) -> FastAPI:
    db = Database(settings.data_dir)
    db.migrate()
    seed_stations(db, settings.stations)
    auth = Auth(settings, db)
    access = Access(settings, auth)
    lock = LoginLock(WRONG_LOGINS, LOCK_SECONDS)
    spotify = SpotifyClient(settings.spotify_client_id, settings.spotify_client_secret, db=db)
    deezer = DeezerClient(db=db)
    matcher = Matcher(db, spotify, deezer)
    recent = RecentLog()
    headers = security_headers(settings.umami_script_url)
    tracking = tracker(settings.umami_script_url, settings.umami_website_id)

    def fetch_feed(mount: str) -> list[Entry]:
        count_request(db, RADIO)
        return fetch(mount)

    syncer = Syncer(settings, db, fetch_feed, on_new_plays=matcher.notify)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        recent.start()  # here, because the web server sets up its own log first
        syncer.start()
        matcher.start()
        try:
            yield
        finally:
            await asyncio.to_thread(syncer.stop)
            await asyncio.to_thread(matcher.stop)
            recent.stop()

    app = FastAPI(
        title="Radio Diary",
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
    app.state.recent = recent

    @app.middleware("http")
    async def control_access(request: Request, call_next) -> Response:
        if request.method == "GET" and (lang := chosen(request)):
            response = change_language(request, lang)
        else:
            response = await access.handle(request, call_next)
        response.headers.update(headers)
        # Always check for a newer version, so an update never mixes old and new files.
        # Answers depend on the login, so a proxy or CDN may only keep the static files.
        static = request.scope["path"].startswith("/static/")
        response.headers.setdefault("Cache-Control", "no-cache" if static else "private, no-cache")
        return response

    @app.exception_handler(RequestValidationError)
    async def not_valid(_: Request, __: RequestValidationError) -> Response:
        return JSONResponse({"detail": "Something in this request is not valid"}, 422)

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

        def failed(reason: str) -> Response:
            return RedirectResponse(f"login?failed={reason}&next={quote(target, safe='')}", 303)

        # Nothing below waits, so many attempts at once are still counted one by one.
        if lock.is_locked():
            return failed("locked")
        if not auth.check_login(username, password):
            who = access.visitor(request)
            log.warning("Failed login from %s", who)
            if not lock.wrong():
                return failed("password")
            log.warning("Logging in is locked for %s minutes, after %s", LOCK_SECONDS // 60, who)
            return failed("locked")
        lock.right()
        response = RedirectResponse(safe_next(target), 303)
        response.set_cookie(
            COOKIE,
            auth.create_session(),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="lax",
            secure=is_https(request),
        )
        return response

    @app.post("/logout")
    def logout(request: Request) -> Response:
        auth.end_session(request.cookies.get(COOKIE))
        response = RedirectResponse("./" if settings.public_access else "login", 303)
        response.delete_cookie(COOKIE)
        return response

    routers = (
        create_api(settings, db, matcher),
        create_admin_api(db, syncer, matcher, deezer, recent),
    )
    for router in routers:
        app.include_router(router)

    @app.get("/login")
    def login_page(request: Request) -> HTMLResponse:
        lang = language(request)
        content = render(
            "Log in",
            path="/login",
            lang=lang,
            content=Template(template("login.html", lang)).substitute(lang=lang),
            scripts=("login",),
            navigation=False,
            domain=settings.domain,
            tracking="" if request.state.owner else tracking,
        )
        return HTMLResponse(content)

    for path, (script, title) in PAGES.items():
        app.add_api_route(path, page(script, title, settings.domain, tracking))

    access.set_routes([*app.routes, *(route for router in routers for route in router.routes)])
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    return app
