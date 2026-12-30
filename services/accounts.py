"""Local accounts and revocable bearer sessions."""

import hashlib
import logging
import secrets
from threading import BoundedSemaphore
from time import time

from fastapi import HTTPException, Request

from abstractions.abstraction import ILayer
from dtos.request.accounts import Credentials, NewUser, Username
from models.identity import Identity
from repositories.accounts import AccountRepository
from utilities.tracing import stage

logger = logging.getLogger("accounts")
SESSION_SECONDS = 8 * 3600


def digest(token):
    return hashlib.sha256(token).digest()



class Accounts(ILayer):
    def __init__(self, path, blocked_users=frozenset(), stores=None):
        self.stores = stores
        self.blocked_users = blocked_users
        self.path = path
        self.repository = AccountRepository(path)
        self.hash_slots = BoundedSemaphore(2)

    def connection(self):
        return self.repository.connection()

    @stage(logger, "accounts.verifier")
    def verifier(self, password, salt):
        if not self.hash_slots.acquire(blocking=False):
            raise HTTPException(429, "Try again later", headers={"Retry-After": "1"})
        try:
            return hashlib.scrypt(
                password.get_secret_value().encode(), salt=salt, n=32768, r=8, p=3, maxmem=64 << 20, dklen=32
            )
        finally:
            self.hash_slots.release()

    @stage(logger, "accounts.identify")
    def identify(self, token):
        key = digest(token)

        row = self.repository.identity(key, time())
        return Identity(*row, key) if row else None

    @stage(logger, "accounts.create")
    def create(self, user: NewUser):
        salt = secrets.token_bytes(16)
        verifier = self.verifier(user.password, salt)
        if not self.repository.create(user, salt, verifier):
            raise HTTPException(409, "Username already exists")
        return {"username": user.username, "role": user.role}

    @stage(logger, "accounts.login")
    def login(self, credentials: Credentials):
        row = self.repository.credentials(credentials.username)
        # Do the same password work for unknown users.
        user_id, salt, expected = row or (None, secrets.token_bytes(16), bytes(32))
        actual = self.verifier(credentials.password, salt)
        if not secrets.compare_digest(actual, expected) or row is None or credentials.username in self.blocked_users:
            raise HTTPException(401, "Invalid credentials")
        if self.stores and self.stores.mongo is not None:
            self.stores.check(user=credentials.username)
        token = secrets.token_urlsafe(32)
        now = int(time())
        if not self.repository.issue(digest(token.encode()), now, now + SESSION_SECONDS, user_id):
            raise HTTPException(401, "Invalid credentials")
        return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_SECONDS}

    @stage(logger, "accounts.remove")
    def remove(self, username: Username, request: Request):
        if username == request.state.identity.username:
            raise HTTPException(409, "Cannot remove your own account")
        if not self.repository.remove(username):
            raise HTTPException(404, "User not found")
        return {"removed": username}

    @stage(logger, "accounts.logout")
    def logout(self, request: Request):
        key = request.state.identity.session
        if key is None:
            raise HTTPException(400, "A user session is required")
        if request.state.identity.external_expiry is not None:
            self.repository.block_token(key, request.state.identity.external_expiry, time())
        else:
            self.repository.revoke(key)
        return {"status": "signed out"}
