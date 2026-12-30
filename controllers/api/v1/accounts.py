from fastapi import Request

from abstractions.controller import ControllerLayer
from decorators.access import Role, access
from dtos.request.accounts import Credentials, NewUser, Username


@access(Role.OPERATOR)
class CreateController(ControllerLayer):
    path = "/auth/users"
    name = "create"
    methods = ("POST",)
    status_code = 201

    def handle(self, user: NewUser):
        return self.orchestrator.execute(user)


@access(Role.OPERATOR)
class RemoveController(ControllerLayer):
    path = "/auth/users/{username}"
    name = "remove"
    methods = ("DELETE",)

    def handle(self, username: Username, request: Request):
        return self.orchestrator.execute(username, request.state.identity)


@access(Role.PUBLIC)
class LoginController(ControllerLayer):
    path = "/auth/login"
    name = "login"
    methods = ("POST",)

    def handle(self, credentials: Credentials):
        return self.orchestrator.execute(credentials)


@access(Role.READER)
class LogoutController(ControllerLayer):
    path = "/auth/logout"
    name = "logout"
    methods = ("POST",)

    def handle(self, request: Request):
        return self.orchestrator.execute(request.state.identity)


@access(Role.READER)
class IdentityController(ControllerLayer):
    path = "/auth/me"
    name = "me"

    def handle(self, request: Request):
        return self.orchestrator.execute(request.state.identity)
