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
    register_dto = DTODependency(Register)
    user_dto = DTODependency(User)

    @IV1Orchestrator.step(__name__, "orchestrator.create")
    def execute(self, user: CreateInput) -> User:
        created = self.service.create(
            self.register_dto(username=user.username, password=user.password, role=user.role)
        )
        return self.user_dto(username=created.username, role=created.role)


class RemoveOrchestrator(IV1Orchestrator[Accounts]):
    delete_account_dto = DTODependency(DeleteAccount)
    removed_dto = DTODependency(Removed)

    @IV1Orchestrator.step(__name__, "orchestrator.remove")
    def execute(self, user: RemoveInput) -> Removed:
        removed = self.service.remove(
            self.delete_account_dto(target=user.username, actor=user.actor_username)
        )
        return self.removed_dto(removed=removed)


class LoginOrchestrator(IV1Orchestrator[Accounts]):
    authenticate_dto = DTODependency(Authenticate)
    login_dto = DTODependency(Login)

    @IV1Orchestrator.step(__name__, "orchestrator.login")
    def execute(self, credentials: LoginInput) -> Login:
        issued = self.service.login(
            self.authenticate_dto(username=credentials.username, password=credentials.password)
        )
        return self.login_dto(
            access_token=issued.token.get_secret_value(), token_type="bearer", expires_in=issued.lifetime
        )


class LogoutOrchestrator(IV1Orchestrator[Accounts]):
    end_session_dto = DTODependency(EndSession)
    logout_dto = DTODependency(Logout)

    @IV1Orchestrator.step(__name__, "orchestrator.logout")
    def execute(self, session: LogoutInput) -> Logout:
        self.service.logout(
            self.end_session_dto(digest=session.session, external_expiry=session.external_expiry)
        )
        return self.logout_dto(status="signed out")


class IdentityOrchestrator(IV1Orchestrator[Accounts]):
    account_profile_dto = DTODependency(AccountProfile)
    user_dto = DTODependency(User)

    @IV1Orchestrator.step(__name__, "orchestrator.me")
    def execute(self, actor: ProfileInput) -> User:
        profile = self.service.profile(
            self.account_profile_dto(username=actor.username, role=actor.role)
        )
        return self.user_dto(username=profile.username, role=profile.role)
