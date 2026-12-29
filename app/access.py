"""Decides about every request before it reaches the app: who may see or do what."""

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from urllib.parse import quote, urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response

from app.auth import COOKIE, Auth
from app.config import Settings
from app.limits import Limiter, parse_address, visitor

log = logging.getLogger(__name__)

type Next = Callable[[Request], Awaitable[Response]]

# Everything that is not listed here needs the login, also when it is added later.
ALWAYS_OPEN = {("GET", "/health"), ("GET", "/login"), ("POST", "/login")}
# Only for reading, and only with PUBLIC_ACCESS.
PUBLIC_PAGES = {"/", "/plays", "/stats", "/song"}
PUBLIC_API = re.compile(
    r"/api/(status|dashboard|plays|stats|stats/songs|stats/details|songs/[0-9]{1,15})"
)
# Left out of every answer to a visitor, wherever they are in it.
PRIVATE_FIELDS = {"favourite", "mount"}

MAX_BODY = 64 * 1024
REQUESTS_PER_MINUTE = 120
CACHE_SECONDS = 60
CACHE_ENTRIES = 100
# The database work for visitors at one time. The rest of the threads are for the owner.
VISITORS_AT_ONCE = 4
MAX_WAIT_SECONDS = 10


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


class Access:
    def __init__(self, settings: Settings, auth: Auth):
        self._public = settings.public_access
        self._domain = settings.domain
        self._auth = auth
        self._requests = Limiter(REQUESTS_PER_MINUTE, 60)
        self._slots = asyncio.Semaphore(VISITORS_AT_ONCE)
        self._cache: dict[str, tuple[float, bytes]] = {}  # address: (end, answer)
        self._warned = False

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
        if owner:
            return await call_next(request)

        if not self._requests.allow(self.visitor(request)):
            response = refuse(request, 429, "Too many requests. Try again in a minute.")
            response.headers["Retry-After"] = "60"
            return response
        if (method, path) in ALWAYS_OPEN:
            return await call_next(request)
        if self._public and method == "GET":
            if path in PUBLIC_PAGES:
                return await call_next(request)
            if PUBLIC_API.fullmatch(path):
                return await self._public_answer(request, call_next)
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Please log in"}, status_code=401)
        query = request.scope["query_string"].decode("latin-1")
        target = quote(path.lstrip("/") + (f"?{query}" if query else ""), safe="")
        return RedirectResponse(f"login?next={target}" if target else "login", 303)

    async def _public_answer(self, request: Request, call_next: Next) -> Response:
        """An API answer without private fields, kept for a minute."""
        key = f"{request.scope['path']}?{request.scope['query_string'].decode('latin-1')}"
        try:
            async with asyncio.timeout(MAX_WAIT_SECONDS):
                await self._slots.acquire()
        except TimeoutError:
            return refuse(request, 503, "The app is busy. Try again in a minute.")
        try:
            ends, body = self._cache.get(key, (0.0, b""))
            if ends > time.monotonic():
                return Response(body, media_type="application/json")
            response = await call_next(request)
            body = b"".join([chunk async for chunk in response.body_iterator])
        finally:
            self._slots.release()
        if response.status_code != 200:
            return Response(body, response.status_code, media_type=response.headers["content-type"])
        answer = without_private(json.loads(body))
        body = json.dumps(answer, ensure_ascii=False, separators=(",", ":")).encode()
        self._cache.pop(key, None)
        while len(self._cache) >= CACHE_ENTRIES:
            del self._cache[next(iter(self._cache))]  # the oldest
        self._cache[key] = (time.monotonic() + CACHE_SECONDS, body)
        return Response(body, media_type="application/json")
