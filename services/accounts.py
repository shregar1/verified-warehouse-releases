"""Local accounts and revocable bearer sessions.

Import Accounts, digest, SESSION_SECONDS from services.accounts. Resolve the service through its dependency provider before invoking business operations.

Class:
    Accounts: Manage local users, credential verification and session revocation.

Method:
    digest(token) (Any): Return digest.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    logger (Logger): Logger for events emitted by this module.
    SESSION_SECONDS (Any): Named value for session seconds.

Example:
    >>> from services.accounts import Accounts
    >>> from inspect import signature
    >>> 'role' in signature(Accounts.service_identity).parameters
    True
"""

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
    """Return digest.

    Args:
        token (Any): Token associated with the operation.

    Returns:
        Any: Digest result.

    Raises:
        None.
    """
    return hashlib.sha256(token).digest()


class Accounts(IService):
    """Manage local users, credential verification and session revocation.

    Attributes:
        account_profile_dto (DTODependency): Injected DTO dependency.
        insert_session_dto (DTODependency): Injected DTO dependency.
        insert_user_dto (DTODependency): Injected DTO dependency.
        issued_token_dto (DTODependency): Injected DTO dependency.
        stores (Any): Stores.
        blocked_users (frozenset): Blocked users.
        path (str | Path): Location of the target resource.
        hash_slots (BoundedSemaphore): Hash slots.
        repository (Any): Data access implementation for this operation.

    Methods:
        service_identity(role) (Any): Create the principal associated with a configured service credential.
        identify_external(credentials, token) (Any): Identify external.
        connection() (Any): Return connection for Accounts.
        verifier(password, salt) (Any): Derive the stored verifier from the supplied password and salt.
        identify(token) (Any): Identify the principal associated with a presented credential.
        profile(identity) (AccountProfile): Return the account information visible to the current principal.
        create(user) (AccountProfile): Register a user with a salted password verifier and an assigned access role.
        login(credentials) (IssuedToken): Check credentials and issue a new session token.
        remove(command) (str): Remove the requested account after checking the acting identity.
        logout(identity) (None): Invalidate the caller’s session or revoke the external token.

    Example:
        >>> from services.accounts import Accounts
        >>> from inspect import signature
        >>> 'role' in signature(Accounts.service_identity).parameters
        True
    """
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
        """Initialize Accounts.

        Args:
            path (str | Path): Location of the target resource.
            blocked_users (frozenset): Blocked users.
            stores (Any): Stores.
            repository (Any): Data access implementation for this operation.
            repository_factory (RepositoryFactory | None): Factory selecting repository implementations for this owner.
            repository_binding (Any): Repository binding.

        Returns:
            None.

        Raises:
            None.
        """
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
        """Resolve the account repository for this execution scope.

        Args:
            None.

        Returns:
            Any: Repository result for Accounts.

        Raises:
            None.
        """
        return self._repository if self._repository is not None else self._binding.get()

    def service_identity(self, role):
        """Create the principal associated with a configured service credential.

        Args:
            role (str): Access level assigned to the principal.

        Returns:
            Any: Service identity result for Accounts.

        Raises:
            None.
        """
        return self.repository.principal(None, role)

    def identify_external(self, credentials, token):
        """Identify external.

        Args:
            credentials (Any): Authentication material for the account.
            token (Any): Token associated with the operation.

        Returns:
            Any: Identify external result for Accounts.

        Raises:
            None.
        """
        return credentials.identify(token, self.repository)

    def connection(self):
        """Return connection for Accounts.

        Args:
            None.

        Returns:
            Any: Connection result for Accounts.

        Raises:
            None.
        """
        return self.repository.connection()

    @stage(logger, "accounts.verifier")
    def verifier(self, password, salt):
        """Derive the stored verifier from the supplied password and salt.

        Args:
            password (str): Secret supplied for credential verification.
            salt (Any): Salt.

        Returns:
            Any: Verifier result for Accounts.

        Raises:
            app.HashBusy: When not self.hash_slots.acquire(blocking=False) evaluates to true.
        """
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
        """Identify the principal associated with a presented credential.

        Args:
            token (Any): Token associated with the operation.

        Returns:
            Any: Identify result for Accounts.

        Raises:
            None.
        """
        return self.repository.session(digest(token), time())

    @stage(logger, "accounts.profile")
    def profile(self, identity: AccountProfile) -> AccountProfile:
        """Return the account information visible to the current principal.

        Args:
            identity (AccountProfile): Principal associated with this request.

        Returns:
            AccountProfile: Identity returned to the caller.

        Raises:
            None.
        """
        return identity

    @stage(logger, "accounts.create")
    def create(self, user: Register) -> AccountProfile:
        """Register a user with a salted password verifier and an assigned access role.

        Args:
            user (Register): User.

        Returns:
            AccountProfile: Create result for Accounts.

        Raises:
            app.DuplicateUsername: When not self.repository.create(record) evaluates to true.
        """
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
        """Check credentials and issue a new session token.

        Args:
            credentials (Authenticate): Authentication material for the account.

        Returns:
            IssuedToken: Login result for Accounts.

        Raises:
            app.InvalidCredentials: The operation reports invalid credentials. When not self.repository.issue(session) evaluates to true.
        """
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
        """Remove the requested account after checking the acting identity.

        Args:
            command (DeleteAccount): Command.

        Returns:
            str: Username returned to the caller.

        Raises:
            app.SelfRemoval: When username == command.actor evaluates to true.
            app.UserNotFound: When not self.repository.remove(username) evaluates to true.
        """
        username = command.target
        if username == command.actor:
            raise ExceptionDependency.create(app.SelfRemoval)
        if not self.repository.remove(username):
            raise ExceptionDependency.create(app.UserNotFound)
        return username

    @stage(logger, "accounts.logout")
    def logout(self, identity: EndSession) -> None:
        """Invalidate the caller’s session or revoke the external token.

        Args:
            identity (EndSession): Principal associated with this request.

        Returns:
            None.

        Raises:
            app.SessionRequired: When key is None evaluates to true.
        """
        key = identity.digest
        if key is None:
            raise ExceptionDependency.create(app.SessionRequired)
        if identity.external_expiry is not None:
            self.repository.block_token(key, identity.external_expiry, time())
        else:
            self.repository.revoke(key)
