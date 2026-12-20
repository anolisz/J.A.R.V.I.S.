from app.memory.database import Database


def test_open_creates_parent_dir_and_tables(tmp_path):
    db = Database(tmp_path / "nested" / "jarvis.sqlite3")
    db.open()
    try:
        tables = {
            row["name"]
            for row in db.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"conversations", "messages"} <= tables
        assert db.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        db.close()
    assert db.connection is None


def test_messages_require_existing_conversation(tmp_path):
    import sqlite3

    import pytest

    db = Database(tmp_path / "jarvis.sqlite3")
    db.open()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            db.connection.execute(
                "INSERT INTO messages (conversation_id, role, content) VALUES ('nope', 'user', 'x')"
            )
    finally:
        db.close()


def test_close_is_idempotent(tmp_path):
    db = Database(tmp_path / "jarvis.sqlite3")
    db.close()
    db.open()
    db.close()
    db.close()
