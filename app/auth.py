"""The single login. The session is a signed cookie, so it survives restarts."""

import hashlib
import hmac
import re
import secrets
import time
from pathlib import Path

from app.config import Settings

COOKIE = "radio_session"
SESSION_SECONDS = 90 * 24 * 3600

# Where the login may send you afterwards: only pages of this app.
NEXT_PATTERN = re.compile(r"(plays|stats|song|favourites|admin)?(\?[\w=&%.+-]*)?", re.ASCII)


def load_secret(settings: Settings) -> str:
    """Use SESSION_SECRET, or generate one and keep it in the data folder."""
    if settings.session_secret:
        return settings.session_secret
    path: Path = settings.data_dir / "session.secret"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32), encoding="ascii")
    return path.read_text(encoding="ascii")


class Auth:
    def __init__(self, settings: Settings):
        self._username = settings.username
        self._password = settings.password
        # Including the login means that changing it ends all sessions.
        material = "\0".join((load_secret(settings), self._username, self._password))
        self._key = hashlib.sha256(material.encode()).digest()

    def check_login(self, username: str, password: str) -> bool:
        same_name = hmac.compare_digest(username.encode(), self._username.encode())
        same_password = hmac.compare_digest(password.encode(), self._password.encode())
        return same_name and same_password

    def _sign(self, expires: str) -> str:
        return hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()

    def create_session(self) -> str:
        expires = str(int(time.time()) + SESSION_SECONDS)
        return f"{expires}.{self._sign(expires)}"

    def check_session(self, cookie: str | None) -> bool:
        expires, _, signature = (cookie or "").partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(expires).encode()):
            return False
        return int(expires) > time.time()


def safe_next(target: str) -> str:
    """A relative address in this app. "?station=1" alone would stay on the login page."""
    if not NEXT_PATTERN.fullmatch(target):
        return "./"
    return f"./{target}"
