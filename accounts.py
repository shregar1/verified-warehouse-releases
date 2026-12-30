"""Local accounts and revocable bearer sessions, independent of warehouse releases."""

import hashlib
import logging
import os
import secrets
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from threading import BoundedSemaphore
from time import time
from typing import Annotated, Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from tracing import stage

logger = logging.getLogger(__name__)

SESSION_SECONDS = 8 * 3600
Username = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{2,63}$")]


class Credentials(BaseModel, extra="forbid"):
    username: Username
    password: SecretStr = Field(min_length=12, max_length=128)


class NewUser(Credentials):
    role: Literal["reader", "operator"] = "reader"


@dataclass(frozen=True)
class Identity:
    username: str | None
    role: str
    session: bytes | None = None


def digest(token):
    return hashlib.sha256(token).digest()


class Accounts:
    def __init__(self, path):
        self.path = path
        self.hash_slots = BoundedSemaphore(2)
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

    @stage(logger, "accounts.verifier")
    def verifier(self, password, salt):
        if not self.hash_slots.acquire(blocking=False):
            raise HTTPException(429, "Try again later", headers={"Retry-After": "1"})
        try:
            return hashlib.scrypt(password.get_secret_value().encode(), salt=salt, n=32768,
                                  r=8, p=3, maxmem=64 << 20, dklen=32)
        finally:
            self.hash_slots.release()

    @stage(logger, "accounts.identify")
    def identify(self, token):
        key = digest(token)
        with self.connection() as db:
            row = db.execute("""
                SELECT username, role FROM sessions JOIN users ON users.id = sessions.user_id
                WHERE digest = ? AND expires > ?
            """, (key, time())).fetchone()
        return Identity(*row, key) if row else None

    @stage(logger, "accounts.create")
    def create(self, user: NewUser):
        salt = secrets.token_bytes(16)
        verifier = self.verifier(user.password, salt)
        with self.connection() as db:
            inserted = db.execute("""
                INSERT INTO users (username, role, salt, verifier) VALUES (?, ?, ?, ?)
                ON CONFLICT(username) DO NOTHING
            """, (user.username, user.role, salt, verifier))
            if not inserted.rowcount:
                raise HTTPException(409, "Username already exists")
        return {"username": user.username, "role": user.role}

    @stage(logger, "accounts.login")
    def login(self, credentials: Credentials):
        with self.connection() as db:
            row = db.execute("SELECT id, salt, verifier FROM users WHERE username = ?",
                             (credentials.username,)).fetchone()
            # Do the same password work for unknown users.
            user_id, salt, expected = row or (None, secrets.token_bytes(16), bytes(32))
            actual = self.verifier(credentials.password, salt)
            if not secrets.compare_digest(actual, expected) or row is None:
                raise HTTPException(401, "Invalid credentials")
            token = secrets.token_urlsafe(32)
            now = int(time())
            db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
            # If the user was deleted during password verification, never bind to a replacement.
            inserted = db.execute("""
                INSERT INTO sessions SELECT ?, id, ? FROM users WHERE id = ?
            """, (digest(token.encode()), now + SESSION_SECONDS, user_id))
            if not inserted.rowcount:
                raise HTTPException(401, "Invalid credentials")
        return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_SECONDS}

    @stage(logger, "accounts.remove")
    def remove(self, username: Username, request: Request):
        if username == request.state.identity.username:
            raise HTTPException(409, "Cannot remove your own account")
        with self.connection() as db:
            if not db.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount:
                raise HTTPException(404, "User not found")
        return {"removed": username}

    @stage(logger, "accounts.logout")
    def logout(self, request: Request):
        key = request.state.identity.session
        if key is None:
            raise HTTPException(400, "A user session is required")
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE digest = ?", (key,))
        return {"status": "signed out"}
