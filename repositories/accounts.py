"""SQLite operations. Credential verification runs outside a write transaction."""

import os
import sqlite3
from contextlib import closing, contextmanager


class AccountRepository:
    def __init__(self, path):
        self.path = path
        # SQLite otherwise uses the process umask, which may allow other users to read.
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
                    role TEXT NOT NULL, salt BLOB NOT NULL, verifier BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    digest BLOB PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires INTEGER NOT NULL
                );
            """)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def identity(self, key, now):
        with self.connection() as db:
            return db.execute(
                """
                SELECT username, role FROM sessions JOIN users ON users.id = sessions.user_id
                WHERE digest = ? AND expires > ?
            """,
                (key, now),
            ).fetchone()

    def create(self, user, salt, verifier):
        with self.connection() as db:
            return db.execute(
                """
                INSERT INTO users (username, role, salt, verifier) VALUES (?, ?, ?, ?)
                ON CONFLICT(username) DO NOTHING
            """,
                (user.username, user.role, salt, verifier),
            ).rowcount

    def credentials(self, username):
        with self.connection() as db:
            return db.execute(
                "SELECT id, salt, verifier FROM users WHERE username = ?", (username,)
            ).fetchone()

    def issue(self, key, now, expires, user_id):
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
            # Never attach a session to a replacement account after password verification.
            return db.execute(
                """
                INSERT INTO sessions SELECT ?, id, ? FROM users WHERE id = ?
            """,
                (key, expires, user_id),
            ).rowcount

    def remove(self, username):
        with self.connection() as db:
            return db.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount

    def revoke(self, key):
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE digest = ?", (key,))
