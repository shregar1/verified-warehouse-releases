from fastapi import Depends, Request

from abstractions.controller import ControllerLayer
from decorators.access import Role, access
from dependencies.services import accounts
from dtos.request.accounts import Credentials, NewUser, Username
from services.accounts import Accounts


class AccountController(ControllerLayer):
    def __init__(self, service: Accounts = Depends(accounts)):
        self.service = service


@access(Role.OPERATOR)
class CreateController(AccountController):
    path = "/auth/users"
    name = "create"
    methods = ("POST",)
    status_code = 201

    def handle(self, user: NewUser):
        return self.service.create(user)


@access(Role.OPERATOR)
class RemoveController(AccountController):
    path = "/auth/users/{username}"
    name = "remove"
    methods = ("DELETE",)

    def handle(self, username: Username, request: Request):
        return self.service.remove(username, request.state.identity)


@access(Role.PUBLIC)
class LoginController(AccountController):
    path = "/auth/login"
    name = "login"
    methods = ("POST",)

    def handle(self, credentials: Credentials):
        return self.service.login(credentials)


@access(Role.READER)
class LogoutController(AccountController):
    path = "/auth/logout"
    name = "logout"
    methods = ("POST",)

    def handle(self, request: Request):
        return self.service.logout(request.state.identity)


@access(Role.READER)
class IdentityController(ControllerLayer):
    path = "/auth/me"
    name = "me"

    def handle(self, request: Request):
        identity = request.state.identity
        return {"username": identity.username, "role": identity.role}
