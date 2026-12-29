"""Decides about every request before it reaches the app: who may see or do what."""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit

from fastapi import Request
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.routing import APIRoute

from app.auth import COOKIE, Auth
from app.config import Settings
from app.footer import footer
from app.limits import Limiter, Turns, parse_address, visitor

log = logging.getLogger(__name__)

type Next = Callable[[Request], Awaitable[Response]]

# Everything that is not listed here needs the login, also when it is added later.
ALWAYS_OPEN = {("GET", "/health"), ("GET", "/login"), ("POST", "/login")}
# Only for reading, and only with PUBLIC_ACCESS.
PUBLIC_PAGES = {"/", "/station/{station_id:int}", "/plays", "/stats", "/song", "/song/{song_id}"}
PERIOD = ("station", "from", "to")
# With the parameters that make a difference. Others are ignored, so they do not avoid the cache.
PUBLIC_API = {
    "/api/status": (),
    "/api/dashboard": ("station",),
    "/api/plays": ("station", "day", "song", "artist", "q", "status", "before", "limit"),
    "/api/search": ("q",),
    "/api/stats": (*PERIOD, "bucket", "song"),
    "/api/stats/songs": (*PERIOD, "offset", "limit"),
    "/api/stats/details": PERIOD,
    "/api/songs/{song_id}": (),
}
# Left out of every answer to a visitor, wherever they are in it.
PRIVATE_FIELDS = {"favourite", "mount"}

MAX_BODY = 64 * 1024
REQUESTS_PER_MINUTE = 120
CACHE_SECONDS = 60
CACHE_ENTRIES = 100
# The database work for visitors at one time. The rest of the threads are for the owner.
VISITORS_AT_ONCE = 4
MAX_WAIT_SECONDS = 30

NOT_FOUND = Template((Path(__file__).parent / "pages/not-found.html").read_text(encoding="utf-8"))


def without_private(value):
    if isinstance(value, dict):
        return {
            name: without_private(item)
            for name, item in value.items()
            if name not in PRIVATE_FIELDS
        }
    if isinstance(value, list):
        return [without_private(item) for item in value]
    return value


def from_another_site(request: Request) -> bool:
    """True if a page of another site, also on the same domain, made the browser send this."""
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        return site not in ("same-origin", "none")
    # Browsers leave that header out over plain HTTP. Other programs send neither.
    origin = request.headers.get("origin")
    if origin is None:
        return False
    try:
        host = host_name(request)
        return not host or urlsplit(origin).hostname != host
    except ValueError:
        return True


def host_name(request: Request) -> str:
    """The domain name or address in the browser, without the port."""
    try:
        return urlsplit(f"//{request.headers.get('host', '')}").hostname or ""
    except ValueError:
        return ""


def refuse(request: Request, status: int, text: str) -> Response:
    if request.scope["path"].startswith("/api/"):
        return JSONResponse({"detail": text}, status_code=status)
    return PlainTextResponse(text, status_code=status)


def root(path: str) -> str:
    """The way back to the home page. All links are relative to it, however deep the address is."""
    return "../" * min(path.count("/") - 1, 20) or "./"


def not_found(request: Request) -> Response:
    path = request.scope["path"]
    if path.startswith("/api/"):
        return refuse(request, 404, "This address does not exist")
    return HTMLResponse(NOT_FOUND.substitute(root=root(path), footer=footer()), status_code=404)


class Access:
    def __init__(self, settings: Settings, auth: Auth):
        self._public = settings.public_access
        self._domain = settings.domain
        self._auth = auth
        self._requests = Limiter(REQUESTS_PER_MINUTE, 60)
        self._slots = asyncio.Semaphore(VISITORS_AT_ONCE)
        self._turns = Turns()
        self._cache: dict[tuple, tuple[float, bytes]] = {}  # address: (end, answer)
        self._warned = False
        self._routes: list[APIRoute] = []

    def set_routes(self, routes: Iterable) -> None:
        """All addresses of the app. Any other address does not exist."""
        self._routes = [route for route in routes if isinstance(route, APIRoute)]

    def _find(self, path: str) -> APIRoute | None:
        return next((route for route in self._routes if route.path_regex.match(path)), None)

    def visitor(self, request: Request) -> str:
        peer = request.client.host if request.client else ""
        return visitor(peer, ",".join(request.headers.getlist("x-forwarded-for")))

    def _right_domain(self, request: Request) -> bool:
        if not self._domain or (host := host_name(request)) == self._domain:
            return True
        # Docker checks the health from inside the container.
        peer = parse_address(request.client.host) if request.client else None
        if request.scope["path"] == "/health" and peer is not None and peer.is_loopback:
            return True
        if not self._warned:
            self._warned = True
            log.warning("Refused a request for %r, because APP_DOMAIN is %s", host, self._domain)
        return False

    async def handle(self, request: Request, call_next: Next) -> Response:
        # Not request.url, which depends on the Host header that the visitor sends.
        path, method = request.scope["path"], request.method
        if not self._right_domain(request):
            return refuse(request, 403, "The app is not available at this address")
        length = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not length.isdecimal():
            return refuse(request, 411, "The size of the request is missing")
        if len(length) > 9 or int(length) > MAX_BODY:
            return refuse(request, 413, "The request is too large")
        if method not in ("GET", "HEAD") and from_another_site(request):
            return refuse(request, 403, "This request came from another site")

        if path.startswith("/static/"):
            return await call_next(request)
        owner = self._auth.check_session(request.cookies.get(COOKIE))
        request.state.owner = owner
        route = self._find(path)
        if owner:
            return await call_next(request) if route else not_found(request)

        if not self._requests.allow(self.visitor(request)):
            response = refuse(request, 429, "Too many requests. Try again in a minute.")
            response.headers["Retry-After"] = "60"
            return response
        if route is None:
            return not_found(request)
        if (method, path) in ALWAYS_OPEN:
            return await call_next(request)
        if self._public and method == "GET":
            if route.path in PUBLIC_PAGES:
                return await call_next(request)
            if route.path in PUBLIC_API:
                return await self._public_answer(request, call_next, PUBLIC_API[route.path])
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Please log in"}, status_code=401)
        query = request.scope["query_string"].decode("latin-1")
        target = quote(path.lstrip("/") + (f"?{query}" if query else ""), safe="")
        login = "login" if path.count("/") == 1 else f"{root(path)}login"
        return RedirectResponse(f"{login}?next={target}" if target else login, 303)

    def _cached(self, key: tuple) -> Response | None:
        ends, body = self._cache.get(key, (0.0, b""))
        return Response(body, media_type="application/json") if ends > time.monotonic() else None

    async def _public_answer(
        self, request: Request, call_next: Next, parameters: tuple[str, ...]
    ) -> Response:
        """An API answer without private fields, kept for a minute."""
        values = request.query_params
        key = (request.scope["path"], *((name, values.get(name)) for name in parameters))
        if cached := self._cached(key):
            return cached
        try:
            async with asyncio.timeout(MAX_WAIT_SECONDS) as waiting:
                # A visitor gets one new answer at a time, and the same answer is only made once.
                async with (
                    self._turns.take(f"visitor {self.visitor(request)}"),
                    self._turns.take(f"answer {key}"),
                ):
                    if cached := self._cached(key):
                        return cached
                    async with self._slots:
                        waiting.reschedule(None)
                        return await self._new_answer(request, call_next, key)
        except TimeoutError:
            return refuse(request, 503, "The app is busy. Try again in a minute.")

    async def _new_answer(self, request: Request, call_next: Next, key: tuple) -> Response:
        response = await call_next(request)
        body = b"".join([chunk async for chunk in response.body_iterator])
        if response.status_code != 200:
            return Response(body, response.status_code, media_type=response.headers["content-type"])
        answer = without_private(json.loads(body))
        body = json.dumps(answer, ensure_ascii=False, separators=(",", ":")).encode()
        self._cache.pop(key, None)
        while len(self._cache) >= CACHE_ENTRIES:
            del self._cache[next(iter(self._cache))]  # the oldest
        self._cache[key] = (time.monotonic() + CACHE_SECONDS, body)
        return Response(body, media_type="application/json")
