"""Local accounts and revocable bearer sessions."""

import hashlib
import logging
import secrets
from threading import BoundedSemaphore
from time import time

from abstractions.abstraction import ILayer
from constants.model import Model
from dependencies.repository import RepositoryBinding
from dtos.request.accounts import Credentials, NewUser, Username
from exceptions import app
from models.identity import Identity
from repositories.accounts import AccountRepository
from utilities.tracing import stage

logger = logging.getLogger("accounts")
SESSION_SECONDS = 8 * 3600


def digest(token):
    return hashlib.sha256(token).digest()



class Accounts(ILayer):
    def __init__(self, path, blocked_users=frozenset(), stores=None, *, repository=None, repository_factory=None):
        self.stores = stores
        self.blocked_users = blocked_users
        self.path = path
        self._repository = repository
        if repository is None:
            AccountRepository.prepare(path)
            self._binding = RepositoryBinding(Model.IDENTITY, repository_factory, path=path, initialize=False)
        self.hash_slots = BoundedSemaphore(2)

    @property
    def repository(self):
        return self._repository if self._repository is not None else self._binding.get()

    def connection(self):
        return self.repository.connection()

    @stage(logger, "accounts.verifier")
    def verifier(self, password, salt):
        if not self.hash_slots.acquire(blocking=False):
            raise app.HashBusy(retry_after=1)
        try:
            return hashlib.scrypt(
                password.get_secret_value().encode(), salt=salt, n=32768, r=8, p=3, maxmem=64 << 20, dklen=32
            )
        finally:
            self.hash_slots.release()

    @stage(logger, "accounts.identify")
    def identify(self, token):
        return self.repository.session(digest(token), time())

    @stage(logger, "accounts.profile")
    def profile(self, identity: Identity):
        return {"username": identity.username, "role": identity.role}

    @stage(logger, "accounts.create")
    def create(self, user: NewUser):
        salt = secrets.token_bytes(16)
        verifier = self.verifier(user.password, salt)
        if not self.repository.create(user, salt, verifier):
            raise app.DuplicateUsername()
        return {"username": user.username, "role": user.role}

    @stage(logger, "accounts.login")
    def login(self, credentials: Credentials):
        row = self.repository.credentials(credentials.username)
        # Do the same password work for unknown users.
        user_id, salt, expected = row or (None, secrets.token_bytes(16), bytes(32))
        actual = self.verifier(credentials.password, salt)
        if not secrets.compare_digest(actual, expected) or row is None or credentials.username in self.blocked_users:
            raise app.InvalidCredentials()
        if self.stores and self.stores.mongo is not None:
            self.stores.check(user=credentials.username)
        token = secrets.token_urlsafe(32)
        now = int(time())
        if not self.repository.issue(digest(token.encode()), now, now + SESSION_SECONDS, user_id):
            raise app.InvalidCredentials()
        return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_SECONDS}

    @stage(logger, "accounts.remove")
    def remove(self, username: Username, identity: Identity):
        if username == identity.username:
            raise app.SelfRemoval()
        if not self.repository.remove(username):
            raise app.UserNotFound()
        return {"removed": username}

    @stage(logger, "accounts.logout")
    def logout(self, identity: Identity):
        key = identity.session
        if key is None:
            raise app.SessionRequired()
        if identity.external_expiry is not None:
            self.repository.block_token(key, identity.external_expiry, time())
        else:
            self.repository.revoke(key)
        return {"status": "signed out"}
