"""Define accounts controllers types.

Import CreateController, RemoveController, LoginController from controllers.api.v1.accounts. Register the controller with the API router during application setup.

Class:
    CreateController: Handle HTTP requests for create.
    RemoveController: Handle HTTP requests for remove.
    LoginController: Handle HTTP requests for login.
    LogoutController: Handle HTTP requests for logout.
    IdentityController: Handle HTTP requests for identity.

Method:
    None.

Var:
    None.

Example:
    >>> from controllers.api.v1.accounts import CreateController
    >>> from inspect import signature
    >>> 'user' in signature(CreateController.handle).parameters
    True
"""

from fastapi import Request

from constants.api.definition import APIDefinition
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from decorators.timer import timer
from dependencies.dto import DTODependency
from dtos.orchestrator.accounts import (
    CreateInput,
    LoginInput,
    LogoutInput,
    ProfileInput,
    RemoveInput,
)
from dtos.request.accounts import Credentials, NewUser, Username


class CreateController(IV1Controller):
    """Handle HTTP requests for create.

    Attributes:
        create_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(user) (Any): Handle the create request and return its response.

    Example:
        >>> from controllers.api.v1.accounts import CreateController
        >>> from inspect import signature
        >>> 'user' in signature(CreateController.handle).parameters
        True
    """
    create_input_dto = DTODependency(CreateInput)

    @api(APIDefinition.CREATE)
    @timer("controller")
    def handle(self, user: NewUser):
        """Handle the create request and return its response.

        Args:
            user (NewUser): User.

        Returns:
            Any: Response for the create endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute(
            self.create_input_dto(username=user.username, password=user.password, role=user.role)
        )


class RemoveController(IV1Controller):
    """Handle HTTP requests for remove.

    Attributes:
        remove_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(username, request) (Any): Handle the remove request and return its response.

    Example:
        >>> from controllers.api.v1.accounts import RemoveController
        >>> from inspect import signature
        >>> 'username' in signature(RemoveController.handle).parameters
        True
    """
    remove_input_dto = DTODependency(RemoveInput)

    @api(APIDefinition.REMOVE)
    @timer("controller")
    def handle(self, username: Username, request: Request):
        """Handle the remove request and return its response.

        Args:
            username (Username): Account name used for lookup.
            request (Request): Incoming request and its scoped state.

        Returns:
            Any: Response for the remove endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute(
            self.remove_input_dto(username=username, actor_username=request.state.identity.username)
        )


class LoginController(IV1Controller):
    """Handle HTTP requests for login.

    Attributes:
        login_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(credentials) (Any): Handle the login request and return its response.

    Example:
        >>> from controllers.api.v1.accounts import LoginController
        >>> from inspect import signature
        >>> 'credentials' in signature(LoginController.handle).parameters
        True
    """
    login_input_dto = DTODependency(LoginInput)

    @api(APIDefinition.LOGIN)
    @timer("controller")
    def handle(self, credentials: Credentials):
        """Handle the login request and return its response.

        Args:
            credentials (Credentials): Authentication material for the account.

        Returns:
            Any: Response for the login endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute(
            self.login_input_dto(username=credentials.username, password=credentials.password)
        )


class LogoutController(IV1Controller):
    """Handle HTTP requests for logout.

    Attributes:
        logout_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(request) (Any): Handle the logout request and return its response.

    Example:
        >>> from controllers.api.v1.accounts import LogoutController
        >>> from inspect import signature
        >>> 'request' in signature(LogoutController.handle).parameters
        True
    """
    logout_input_dto = DTODependency(LogoutInput)

    @api(APIDefinition.LOGOUT)
    @timer("controller")
    def handle(self, request: Request):
        """Handle the logout request and return its response.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            Any: Response for the logout endpoint.

        Raises:
            None.
        """
        actor = request.state.identity
        return self.orchestrator.execute(
            self.logout_input_dto(session=actor.session, external_expiry=actor.external_expiry)
        )


class IdentityController(IV1Controller):
    """Handle HTTP requests for identity.

    Attributes:
        profile_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(request) (Any): Handle the identity request and return its response.

    Example:
        >>> from controllers.api.v1.accounts import IdentityController
        >>> from inspect import signature
        >>> 'request' in signature(IdentityController.handle).parameters
        True
    """
    profile_input_dto = DTODependency(ProfileInput)

    @api(APIDefinition.ME)
    @timer("controller")
    def handle(self, request: Request):
        """Handle the identity request and return its response.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            Any: Response for the identity endpoint.

        Raises:
            None.
        """
        actor = request.state.identity
        return self.orchestrator.execute(
            self.profile_input_dto(username=actor.username, role=actor.role)
        )
