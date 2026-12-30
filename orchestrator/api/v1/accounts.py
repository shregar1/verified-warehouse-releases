"""Define accounts orchestrator types.

Import CreateOrchestrator, RemoveOrchestrator, LoginOrchestrator from orchestrator.api.v1.accounts.

Class:
    CreateOrchestrator: Coordinate the services needed for create.
    RemoveOrchestrator: Coordinate the services needed for remove.
    LoginOrchestrator: Coordinate the services needed for login.
    LogoutOrchestrator: Coordinate the services needed for logout.
    IdentityOrchestrator: Coordinate the services needed for identity.

Method:
    None.

Var:
    None.

Example:
    >>> from orchestrator.api.v1.accounts import CreateOrchestrator
    >>> from inspect import signature
    >>> 'user' in signature(CreateOrchestrator.execute).parameters
    True
"""

from dependencies.dto import DTODependency
from dtos.orchestrator.accounts import (
    CreateInput,
    LoginInput,
    LogoutInput,
    ProfileInput,
    RemoveInput,
)
from dtos.response.payloads import Login, Logout, Removed, User
from dtos.service.accounts import (
    AccountProfile,
    Authenticate,
    DeleteAccount,
    EndSession,
    Register,
)
from orchestrator.api.v1.abstraction import IV1Orchestrator
from services.accounts import Accounts


class CreateOrchestrator(IV1Orchestrator[Accounts]):
    """Coordinate the services needed for create.

    Attributes:
        register_dto (DTODependency): Injected DTO dependency.
        user_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(user) (User): Run the create operation.

    Example:
        >>> from orchestrator.api.v1.accounts import CreateOrchestrator
        >>> from inspect import signature
        >>> 'user' in signature(CreateOrchestrator.execute).parameters
        True
    """
    register_dto = DTODependency(Register)
    user_dto = DTODependency(User)

    @IV1Orchestrator.step(__name__, "orchestrator.create")
    def execute(self, user: CreateInput) -> User:
        """Run the create operation.

        Args:
            user (CreateInput): User.

        Returns:
            User: Outcome of the create orchestrator operation.

        Raises:
            None.
        """
        created = self.service.create(
            self.register_dto(username=user.username, password=user.password, role=user.role)
        )
        return self.user_dto(username=created.username, role=created.role)


class RemoveOrchestrator(IV1Orchestrator[Accounts]):
    """Coordinate the services needed for remove.

    Attributes:
        delete_account_dto (DTODependency): Injected DTO dependency.
        removed_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(user) (Removed): Run the remove operation.

    Example:
        >>> from orchestrator.api.v1.accounts import RemoveOrchestrator
        >>> from inspect import signature
        >>> 'user' in signature(RemoveOrchestrator.execute).parameters
        True
    """
    delete_account_dto = DTODependency(DeleteAccount)
    removed_dto = DTODependency(Removed)

    @IV1Orchestrator.step(__name__, "orchestrator.remove")
    def execute(self, user: RemoveInput) -> Removed:
        """Run the remove operation.

        Args:
            user (RemoveInput): User.

        Returns:
            Removed: Outcome of the remove orchestrator operation.

        Raises:
            None.
        """
        removed = self.service.remove(
            self.delete_account_dto(target=user.username, actor=user.actor_username)
        )
        return self.removed_dto(removed=removed)


class LoginOrchestrator(IV1Orchestrator[Accounts]):
    """Coordinate the services needed for login.

    Attributes:
        authenticate_dto (DTODependency): Injected DTO dependency.
        login_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(credentials) (Login): Run the login operation.

    Example:
        >>> from orchestrator.api.v1.accounts import LoginOrchestrator
        >>> from inspect import signature
        >>> 'credentials' in signature(LoginOrchestrator.execute).parameters
        True
    """
    authenticate_dto = DTODependency(Authenticate)
    login_dto = DTODependency(Login)

    @IV1Orchestrator.step(__name__, "orchestrator.login")
    def execute(self, credentials: LoginInput) -> Login:
        """Run the login operation.

        Args:
            credentials (LoginInput): Authentication material for the account.

        Returns:
            Login: Outcome of the login orchestrator operation.

        Raises:
            None.
        """
        issued = self.service.login(
            self.authenticate_dto(username=credentials.username, password=credentials.password)
        )
        return self.login_dto(
            access_token=issued.token.get_secret_value(), token_type="bearer", expires_in=issued.lifetime
        )


class LogoutOrchestrator(IV1Orchestrator[Accounts]):
    """Coordinate the services needed for logout.

    Attributes:
        end_session_dto (DTODependency): Injected DTO dependency.
        logout_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(session) (Logout): Run the logout operation.

    Example:
        >>> from orchestrator.api.v1.accounts import LogoutOrchestrator
        >>> from inspect import signature
        >>> 'session' in signature(LogoutOrchestrator.execute).parameters
        True
    """
    end_session_dto = DTODependency(EndSession)
    logout_dto = DTODependency(Logout)

    @IV1Orchestrator.step(__name__, "orchestrator.logout")
    def execute(self, session: LogoutInput) -> Logout:
        """Run the logout operation.

        Args:
            session (LogoutInput): Session.

        Returns:
            Logout: Outcome of the logout orchestrator operation.

        Raises:
            None.
        """
        self.service.logout(
            self.end_session_dto(digest=session.session, external_expiry=session.external_expiry)
        )
        return self.logout_dto(status="signed out")


class IdentityOrchestrator(IV1Orchestrator[Accounts]):
    """Coordinate the services needed for identity.

    Attributes:
        account_profile_dto (DTODependency): Injected DTO dependency.
        user_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(actor) (User): Run the identity operation.

    Example:
        >>> from orchestrator.api.v1.accounts import IdentityOrchestrator
        >>> from inspect import signature
        >>> 'actor' in signature(IdentityOrchestrator.execute).parameters
        True
    """
    account_profile_dto = DTODependency(AccountProfile)
    user_dto = DTODependency(User)

    @IV1Orchestrator.step(__name__, "orchestrator.me")
    def execute(self, actor: ProfileInput) -> User:
        """Run the identity operation.

        Args:
            actor (ProfileInput): Principal performing the operation.

        Returns:
            User: Outcome of the identity orchestrator operation.

        Raises:
            None.
        """
        profile = self.service.profile(
            self.account_profile_dto(username=actor.username, role=actor.role)
        )
        return self.user_dto(username=profile.username, role=profile.role)
