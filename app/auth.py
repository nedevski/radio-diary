"""The single login. The session is a signed cookie, so it survives restarts.

Only sessions that were logged out are saved, so that a copied cookie stops working too.
"""

import hashlib
import hmac
import os
import re
import secrets
import time
from pathlib import Path

from app.config import Settings
from app.db import Database

COOKIE = "radio_session"
SESSION_SECONDS = 90 * 24 * 3600

# Where the login may send you afterwards: only pages of this app.
NEXT_PATTERN = re.compile(
    r"(plays|stats|song|favourites|match|admin|station/\d+|song/[\w-]+)?(\?[\w=&%.+-]*)?", re.ASCII
)


def load_secret(settings: Settings) -> str:
    """Use SESSION_SECRET, or generate one and keep it in the data folder."""
    if settings.session_secret:
        return settings.session_secret
    path: Path = settings.data_dir / "session.secret"
    if path.exists() and (secret := path.read_text(encoding="ascii")).strip():
        return secret
    # Written under another name first, so a crash never leaves a file that is not complete.
    secret = secrets.token_hex(32)
    partial = path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    partial.touch(mode=0o600)
    partial.write_text(secret, encoding="ascii")
    os.replace(partial, path)
    return secret


class Auth:
    def __init__(self, settings: Settings, db: Database):
        self._db = db
        self._username = settings.username
        self._password = settings.password
        # Including the login means that changing it ends all sessions.
        material = "\0".join((load_secret(settings), self._username, self._password))
        self._key = hashlib.sha256(material.encode()).digest()
        with db.connect() as conn:
            conn.execute("DELETE FROM ended_sessions WHERE expires_at < ?", (int(time.time()),))
            self._ended = {row["id"] for row in conn.execute("SELECT id FROM ended_sessions")}

    def check_login(self, username: str, password: str) -> bool:
        same_name = hmac.compare_digest(username.encode(), self._username.encode())
        same_password = hmac.compare_digest(password.encode(), self._password.encode())
        return same_name and same_password

    def _sign(self, session: str) -> str:
        return hmac.new(self._key, session.encode(), hashlib.sha256).hexdigest()

    def create_session(self) -> str:
        expires = str(int(time.time()) + SESSION_SECONDS)
        session = f"{expires}.{secrets.token_hex(16)}"
        return f"{session}.{self._sign(session)}"

    def check_session(self, cookie: str | None) -> bool:
        session, _, signature = (cookie or "").rpartition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(session).encode()):
            return False
        expires, _, session_id = session.partition(".")
        # Cookies from before sessions had an ID cannot be ended, so they do not count.
        return bool(session_id) and session_id not in self._ended and int(expires) > time.time()

    def end_session(self, cookie: str | None) -> None:
        if cookie is None or not self.check_session(cookie):
            return
        expires, session_id, _ = cookie.split(".")
        with self._db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO ended_sessions (id, expires_at) VALUES (?, ?)",
                (session_id, int(expires)),
            )
        self._ended.add(session_id)


def safe_next(target: str) -> str:
    """A relative address in this app. "?x=1" alone would stay on the login page."""
    if not NEXT_PATTERN.fullmatch(target):
        return "./"
    return f"./{target}"
