"""SQLite operations. Credential verification runs outside a write transaction."""

import os
import sqlite3
from contextlib import closing, contextmanager

from fastapi import Depends, params

from constants.model import Model
from dependencies.dto import DTODependency
from dependencies.model import ModelDependency
from dtos.repository.accounts import (
    InsertSession,
    InsertUser,
    PasswordRecord,
    SessionIdentity,
)
from migrations.accounts import migrate
from models.identity import Identity
from repositories.abstraction import IRepository


class AccountRepository(IRepository):
    password_record_dto = DTODependency(PasswordRecord)
    session_identity_dto = DTODependency(SessionIdentity)

    def __init__(
        self, path, *, model: type[Identity] = Depends(ModelDependency(Model.IDENTITY)), initialize=True
    ):
        self.model = model.dependency.resolve() if isinstance(model, params.Depends) else model
        self.path = path
        if initialize:
            self.prepare(path)

    @staticmethod
    def prepare(path):
        # SQLite otherwise uses the process umask, which may allow other users to read.
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            migrate(db)

    @IRepository.step(__name__, "repository.accounts.principal")
    def principal(self, username, role, *args, **kwargs):
        return self.model(username, role, *args, **kwargs)

    @IRepository.step(__name__, "repository.accounts.session")
    def session(self, key, now):
        row = self.identity(key, now)
        if row is None:
            return None
        username, role, user_id, user_urn, user_type_id = row
        return self.principal(
            username, role, key, user_id=user_id, user_urn=user_urn, user_type_id=user_type_id
        )

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    @IRepository.step(__name__, "repository.accounts.identity")
    def identity(self, key, now) -> SessionIdentity | None:
        with self.connection() as db:
            row = db.execute(
                """
                SELECT u.username, t.code, u.id, u.urn, t.id FROM sessions s
                JOIN users u ON u.id = s.user_id JOIN user_type_lk t ON t.id = u.user_type_id
                WHERE s.digest = ? AND s.expires > ?
                  AND NOT (s.is_deleted OR u.is_deleted OR t.is_deleted)
            """,
                (key, now),
            ).fetchone()

        return self.session_identity_dto(*row) if row else None

    @IRepository.step(__name__, "repository.accounts.create")
    def create(self, user: InsertUser):
        with self.connection() as db:
            return db.execute(
                """
                INSERT INTO users (username, user_type_id, salt, verifier)
                SELECT ?, id, ?, ? FROM user_type_lk WHERE code = ? AND NOT is_deleted
                ON CONFLICT(username) DO NOTHING
            """,
                (user.username, user.salt, user.verifier, user.role),
            ).rowcount

    @IRepository.step(__name__, "repository.accounts.credentials")
    def credentials(self, username) -> PasswordRecord | None:
        with self.connection() as db:
            row = db.execute(
                """SELECT u.id, u.salt, u.verifier FROM users u
                   JOIN user_type_lk t ON t.id = u.user_type_id
                   WHERE u.username = ? AND NOT (u.is_deleted OR t.is_deleted)""",
                (username,),
            ).fetchone()

        return self.password_record_dto(user_id=row[0], salt=row[1], verifier=row[2]) if row else None

    @IRepository.step(__name__, "repository.accounts.issue")
    def issue(self, session: InsertSession):
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE expires <= ?", (session.issued_at,))
            # Never attach a session to a replacement account after password verification.
            return db.execute(
                """
                INSERT INTO sessions(digest,user_id,expires)
                SELECT ?, u.id, ? FROM users u JOIN user_type_lk t ON t.id=u.user_type_id
                WHERE u.id = ? AND NOT (u.is_deleted OR t.is_deleted)
            """,
                (session.digest, session.expires_at, session.user_id),
            ).rowcount

    @IRepository.step(__name__, "repository.accounts.remove")
    def remove(self, username):
        with self.connection() as db:
            return db.execute("DELETE FROM users WHERE username = ?", (username,)).rowcount

    @IRepository.step(__name__, "repository.accounts.revoke")
    def revoke(self, key):
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE digest = ?", (key,))

    @IRepository.step(__name__, "repository.revoked")
    def revoked(self, key, now):
        with self.connection() as db:
            return db.execute(
                "SELECT 1 FROM revoked WHERE digest=? AND expires>?", (key, now)
            ).fetchone()

    @IRepository.step(__name__, "repository.block_token")
    def block_token(self, key, expires, now):
        with self.connection() as db:
            db.execute("DELETE FROM revoked WHERE expires <= ?", (now,))
            db.execute("INSERT OR IGNORE INTO revoked(digest,expires) VALUES (?, ?)", (key, expires))
