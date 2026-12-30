import sqlite3

import pytest

from app.db import DAILY_BACKUPS, MIGRATIONS, Database, DatabaseError


def migrations(path, *scripts):
    path.mkdir()
    for number, script in enumerate(scripts, 1):
        (path / f"{number:03}_step.sql").write_text(script)
    return path


def test_migrate_twice_keeps_data(db):
    with db.connect() as conn:
        conn.execute("INSERT INTO stations (mount, name, sort_order) VALUES ('A', 'А', 1)")
    db.migrate()
    with db.connect() as conn:
        assert conn.execute("SELECT name FROM stations").fetchone()[0] == "А"
    assert not db.backup_dir.exists()


def test_upgrade_copies_the_old_database_first(tmp_path):
    db = Database(tmp_path / "data")
    db.migrate(migrations(tmp_path / "v1", "CREATE TABLE a (x);INSERT INTO a VALUES (7);"))
    db.migrate(migrations(tmp_path / "v2", "", "ALTER TABLE a ADD y;"))
    with db.connect() as conn:
        assert tuple(conn.execute("SELECT * FROM a").fetchone()) == (7, None)
    [backup] = db.backup_dir.glob("before-upgrade-1-*.db")
    copy = sqlite3.connect(backup)
    assert copy.execute("SELECT * FROM a").fetchone() == (7,)
    copy.close()


def test_saved_covers_become_larger(db):
    small, deezer = "https://i.scdn.co/image/ab67616d00004851abc", "https://cdn.dzcdn.net/a.jpg"
    with db.connect() as conn:
        conn.executemany(
            """INSERT INTO songs (id, artist, title, main_artist, artist_key, title_key,
                match_status, cover_url, created_at)
            VALUES (?, '', '', '', '', '', 'matched', ?, 1)""",
            [("1", small), ("2", deezer), ("3", None)],
        )
        script = next(MIGRATIONS.glob("005_*.sql")).read_text(encoding="utf-8")
        conn.executescript(script)
        covers = [row[0] for row in conn.execute("SELECT cover_url FROM songs ORDER BY id")]
    assert covers == ["https://i.scdn.co/image/ab67616d00001e02abc", deezer, None]


def test_failed_upgrade_changes_nothing(tmp_path):
    db = Database(tmp_path / "data")
    db.migrate(migrations(tmp_path / "v1", "CREATE TABLE a (x);"))
    broken = migrations(tmp_path / "v2", "", "CREATE TABLE b (x); BROKEN;")
    with pytest.raises(DatabaseError):
        db.migrate(broken)
    with db.connect() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        assert conn.execute("SELECT name FROM sqlite_master").fetchall()[0][0] == "a"


def test_newer_database_is_refused(db):
    with db.connect() as conn:
        conn.execute("PRAGMA user_version = 999")
    with pytest.raises(DatabaseError, match="newer than this app"):
        db.migrate()


def test_transaction_is_all_or_nothing(db):
    with pytest.raises(RuntimeError), db.transaction() as conn:
        conn.execute("INSERT INTO stations (mount, name, sort_order) VALUES ('A', 'A', 1)")
        raise RuntimeError
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM stations").fetchone()[0] == 0


def test_daily_backup_keeps_the_newest(db):
    for day in range(1, 20):
        db.daily_backup(f"2026-01-{day:02}")
    db.daily_backup("2026-01-19")
    names = sorted(f.name for f in db.backup_dir.iterdir())
    assert len(names) == DAILY_BACKUPS
    assert names[0] == "daily-2026-01-06.db"
    assert names[-1] == "daily-2026-01-19.db"
