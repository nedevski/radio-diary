"""The web app: pages, login and health check."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.auth import COOKIE, SESSION_SECONDS, Auth, safe_next
from app.config import Settings
from app.db import Database
from app.sync import Syncer, seed_stations

log = logging.getLogger(__name__)

HERE = Path(__file__).parent
PAGES = {"/": "index", "/login": "login"}
SECURITY_HEADERS = {
    # Song names come from other services, so scripts may only come from this app.
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: https://i.scdn.co; "
        "style-src 'self' 'unsafe-inline'; frame-src https://open.spotify.com; "
        "frame-ancestors 'self'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


def page(name: str) -> Callable[[], FileResponse]:
    """An endpoint without parameters that serves one fixed page."""
    path = HERE / "pages" / f"{name}.html"
    return lambda: FileResponse(path)


def create_app(settings: Settings) -> FastAPI:
    db = Database(settings.data_dir)
    db.migrate()
    seed_stations(db, settings.stations)
    auth = Auth(settings)
    syncer = Syncer(settings, db)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        syncer.start()
        yield
        await asyncio.to_thread(syncer.stop)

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

    @app.middleware("http")
    async def require_login(request: Request, call_next) -> Response:
        path = request.url.path
        public = path in ("/health", "/login") or path.startswith("/static/")
        if public or auth.check_session(request.cookies.get(COOKIE)):
            response = await call_next(request)
        elif path.startswith("/api/"):
            response = JSONResponse({"detail": "Please log in"}, status_code=401)
        else:
            query = f"?{request.url.query}" if request.url.query else ""
            target = quote(path.lstrip("/") + query, safe="")
            response = RedirectResponse(f"login?next={target}" if target else "login", 303)
        response.headers.update(SECURITY_HEADERS)
        # Always check for a newer version, so an update never mixes old and new files.
        response.headers.setdefault("Cache-Control", "no-cache")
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
        if not auth.check_login(username, password):
            log.warning("Failed login")
            await asyncio.sleep(1)  # slows down guessing
            return RedirectResponse(f"login?failed=1&next={quote(target, safe='')}", 303)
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
    def logout() -> Response:
        response = RedirectResponse("login", 303)
        response.delete_cookie(COOKIE)
        return response

    for path, name in PAGES.items():
        app.add_api_route(path, page(name), response_class=FileResponse)

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    return app
