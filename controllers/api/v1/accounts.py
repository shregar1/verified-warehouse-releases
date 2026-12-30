from fastapi import Request

from abstractions.controller import ControllerLayer
from decorators.access import Role, access
from dtos.orchestrator.accounts import (
    CreateInput,
    LoginInput,
    LogoutInput,
    ProfileInput,
    RemoveInput,
)
from dtos.request.accounts import Credentials, NewUser, Username


@access(Role.OPERATOR)
class CreateController(ControllerLayer):
    path = "/auth/users"
    name = "create"
    methods = ("POST",)
    status_code = 201

    def handle(self, user: NewUser):
        return self.orchestrator.execute(
            CreateInput(username=user.username, password=user.password, role=user.role)
        )


@access(Role.OPERATOR)
class RemoveController(ControllerLayer):
    path = "/auth/users/{username}"
    name = "remove"
    methods = ("DELETE",)

    def handle(self, username: Username, request: Request):
        return self.orchestrator.execute(
            RemoveInput(username=username, actor_username=request.state.identity.username)
        )


@access(Role.PUBLIC)
class LoginController(ControllerLayer):
    path = "/auth/login"
    name = "login"
    methods = ("POST",)

    def handle(self, credentials: Credentials):
        return self.orchestrator.execute(
            LoginInput(username=credentials.username, password=credentials.password)
        )


@access(Role.READER)
class LogoutController(ControllerLayer):
    path = "/auth/logout"
    name = "logout"
    methods = ("POST",)

    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(
            LogoutInput(session=actor.session, external_expiry=actor.external_expiry)
        )


@access(Role.READER)
class IdentityController(ControllerLayer):
    path = "/auth/me"
    name = "me"

    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(ProfileInput(username=actor.username, role=actor.role))
