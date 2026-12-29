"""SQLite access, schema upgrades and backups."""

import logging
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).parent / "migrations"
DAILY_BACKUPS = 14


class DatabaseError(Exception):
    """The database cannot be used."""


class Database:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "radio.db"
        self.backup_dir = data_dir / "backups"

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection. Statements outside transaction() are saved at once."""
        # The default rollback journal is used on purpose: WAL needs shared memory, which
        # does not work reliably on every file system a data folder can be on.
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        with closing(conn):
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a connection where either everything is saved or nothing is."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.rollback()
                raise
            conn.commit()

    def migrate(self, migrations: Path = MIGRATIONS) -> None:
        """Bring the schema up to date, copying an existing database first."""
        files = {int(re.match(r"\d+", f.name)[0]): f for f in sorted(migrations.glob("*.sql"))}
        latest = max(files)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.connect() as conn:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                if version > latest:
                    raise DatabaseError(
                        f"the database (version {version}) is newer than this app (version "
                        f"{latest}). Use a newer image, or restore a before-upgrade backup"
                    )
                if 0 < version < latest:
                    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
                    self.backup(f"before-upgrade-{version}-{stamp}.db")
                for number in range(version + 1, latest + 1):
                    script = files[number].read_text(encoding="utf-8")
                    try:
                        conn.executescript(
                            f"BEGIN IMMEDIATE;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;"
                        )
                    except sqlite3.Error:
                        conn.rollback()
                        raise
                    log.info("Database upgraded to version %s", number)
        except (OSError, sqlite3.Error) as error:
            raise DatabaseError(
                f"cannot use {self.path}: {error}. Check that the data folder exists and "
                "belongs to PUID:PGID"
            ) from error

    def backup(self, name: str) -> Path:
        self.backup_dir.mkdir(exist_ok=True)
        target = self.backup_dir / name
        partial = target.with_suffix(".partial")
        partial.unlink(missing_ok=True)
        with self.connect() as conn, closing(sqlite3.connect(partial)) as copy:
            conn.backup(copy)
        os.replace(partial, target)
        log.info("Database copied to %s", target)
        return target

    def daily_backup(self, today: str) -> None:
        """Copy the database once a day and keep the newest copies."""
        name = f"daily-{today}.db"
        if (self.backup_dir / name).exists():
            return
        self.backup(name)
        for old in sorted(self.backup_dir.glob("daily-*.db"))[:-DAILY_BACKUPS]:
            old.unlink()
