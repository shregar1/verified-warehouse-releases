from fastapi import Request

from constants.api.definition import APIDefinition
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from decorators.timer import timer
from dtos.orchestrator.accounts import (
    CreateInput,
    LoginInput,
    LogoutInput,
    ProfileInput,
    RemoveInput,
)
from dtos.request.accounts import Credentials, NewUser, Username


class CreateController(IV1Controller):
    @api(APIDefinition.CREATE)
    @timer("controller")
    def handle(self, user: NewUser):
        return self.orchestrator.execute(
            CreateInput(username=user.username, password=user.password, role=user.role)
        )


class RemoveController(IV1Controller):
    @api(APIDefinition.REMOVE)
    @timer("controller")
    def handle(self, username: Username, request: Request):
        return self.orchestrator.execute(
            RemoveInput(username=username, actor_username=request.state.identity.username)
        )


class LoginController(IV1Controller):
    @api(APIDefinition.LOGIN)
    @timer("controller")
    def handle(self, credentials: Credentials):
        return self.orchestrator.execute(
            LoginInput(username=credentials.username, password=credentials.password)
        )


class LogoutController(IV1Controller):
    @api(APIDefinition.LOGOUT)
    @timer("controller")
    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(
            LogoutInput(session=actor.session, external_expiry=actor.external_expiry)
        )


class IdentityController(IV1Controller):
    @api(APIDefinition.ME)
    @timer("controller")
    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(ProfileInput(username=actor.username, role=actor.role))
