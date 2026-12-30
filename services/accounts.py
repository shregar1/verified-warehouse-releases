"""Local accounts and revocable bearer sessions."""

import hashlib
import logging
import secrets
from threading import BoundedSemaphore
from time import time

from constants.model import Model
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.repository import RepositoryBinding
from dependencies.utility import UtilityDependency
from dtos.repository.accounts import InsertSession, InsertUser
from dtos.service.accounts import (
    AccountProfile,
    Authenticate,
    DeleteAccount,
    EndSession,
    IssuedToken,
    Register,
)
from exceptions import app
from services.abstraction import IService

stage = UtilityDependency("stage").get()


logger = logging.getLogger(__name__)
SESSION_SECONDS = 8 * 3600


def digest(token):
    return hashlib.sha256(token).digest()


class Accounts(IService):
    account_profile_dto = DTODependency(AccountProfile)
    insert_session_dto = DTODependency(InsertSession)
    insert_user_dto = DTODependency(InsertUser)
    issued_token_dto = DTODependency(IssuedToken)

    def __init__(
        self,
        path,
        blocked_users=frozenset(),
        stores=None,
        *,
        repository=None,
        repository_factory=None,
        repository_binding=None,
    ):
        self.stores = stores
        self.blocked_users = blocked_users
        self.path = path
        self._repository = repository
        if repository is None:
            self._binding = repository_binding or RepositoryBinding(
                Model.IDENTITY, repository_factory, path=path, initialize=False
            )
            self._binding.standalone.prepare(path)
        self.hash_slots = BoundedSemaphore(2)

    @property
    def repository(self):
        return self._repository if self._repository is not None else self._binding.get()

    def service_identity(self, role):
        return self.repository.principal(None, role)

    def identify_external(self, credentials, token):
        return credentials.identify(token, self.repository)

    def connection(self):
        return self.repository.connection()

    @stage(logger, "accounts.verifier")
    def verifier(self, password, salt):
        if not self.hash_slots.acquire(blocking=False):
            raise ExceptionDependency.create(app.HashBusy, retry_after=1)
        try:
            return hashlib.scrypt(
                password.get_secret_value().encode(),
                salt=salt,
                n=32768,
                r=8,
                p=3,
                maxmem=64 << 20,
                dklen=32,
            )
        finally:
            self.hash_slots.release()

    @stage(logger, "accounts.identify")
    def identify(self, token):
        return self.repository.session(digest(token), time())

    @stage(logger, "accounts.profile")
    def profile(self, identity: AccountProfile) -> AccountProfile:
        return identity

    @stage(logger, "accounts.create")
    def create(self, user: Register) -> AccountProfile:
        salt = secrets.token_bytes(16)
        verifier = self.verifier(user.password, salt)
        record = self.insert_user_dto(
            username=user.username, role=user.role, salt=salt, verifier=verifier
        )
        if not self.repository.create(record):
            raise ExceptionDependency.create(app.DuplicateUsername)
        return self.account_profile_dto(username=user.username, role=user.role)

    @stage(logger, "accounts.login")
    def login(self, credentials: Authenticate) -> IssuedToken:
        row = self.repository.credentials(credentials.username)
        # Do the same password work for unknown users.
        salt = row.salt if row else secrets.token_bytes(16)
        expected = row.verifier if row else bytes(32)
        actual = self.verifier(credentials.password, salt)
        if (
            not secrets.compare_digest(actual, expected)
            or row is None
            or credentials.username in self.blocked_users
        ):
            raise ExceptionDependency.create(app.InvalidCredentials)
        if self.stores and self.stores.mongo is not None:
            self.stores.check(user=credentials.username)
        token = secrets.token_urlsafe(32)
        now = int(time())
        session = self.insert_session_dto(
            digest=digest(token.encode()),
            issued_at=now,
            expires_at=now + SESSION_SECONDS,
            user_id=row.user_id,
        )
        if not self.repository.issue(session):
            raise ExceptionDependency.create(app.InvalidCredentials)
        return self.issued_token_dto(token=token, lifetime=SESSION_SECONDS)

    @stage(logger, "accounts.remove")
    def remove(self, command: DeleteAccount) -> str:
        username = command.target
        if username == command.actor:
            raise ExceptionDependency.create(app.SelfRemoval)
        if not self.repository.remove(username):
            raise ExceptionDependency.create(app.UserNotFound)
        return username

    @stage(logger, "accounts.logout")
    def logout(self, identity: EndSession) -> None:
        key = identity.digest
        if key is None:
            raise ExceptionDependency.create(app.SessionRequired)
        if identity.external_expiry is not None:
            self.repository.block_token(key, identity.external_expiry, time())
        else:
            self.repository.revoke(key)
