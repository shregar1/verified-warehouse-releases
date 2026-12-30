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
    create_input_dto = DTODependency(CreateInput)

    @api(APIDefinition.CREATE)
    @timer("controller")
    def handle(self, user: NewUser):
        return self.orchestrator.execute(
            self.create_input_dto(username=user.username, password=user.password, role=user.role)
        )


class RemoveController(IV1Controller):
    remove_input_dto = DTODependency(RemoveInput)

    @api(APIDefinition.REMOVE)
    @timer("controller")
    def handle(self, username: Username, request: Request):
        return self.orchestrator.execute(
            self.remove_input_dto(username=username, actor_username=request.state.identity.username)
        )


class LoginController(IV1Controller):
    login_input_dto = DTODependency(LoginInput)

    @api(APIDefinition.LOGIN)
    @timer("controller")
    def handle(self, credentials: Credentials):
        return self.orchestrator.execute(
            self.login_input_dto(username=credentials.username, password=credentials.password)
        )


class LogoutController(IV1Controller):
    logout_input_dto = DTODependency(LogoutInput)

    @api(APIDefinition.LOGOUT)
    @timer("controller")
    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(
            self.logout_input_dto(session=actor.session, external_expiry=actor.external_expiry)
        )


class IdentityController(IV1Controller):
    profile_input_dto = DTODependency(ProfileInput)

    @api(APIDefinition.ME)
    @timer("controller")
    def handle(self, request: Request):
        actor = request.state.identity
        return self.orchestrator.execute(
            self.profile_input_dto(username=actor.username, role=actor.role)
        )
