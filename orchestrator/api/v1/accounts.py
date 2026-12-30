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
    @IV1Orchestrator.step(__name__, "orchestrator.create")
    def execute(self, user: CreateInput) -> User:
        created = self.service.create(
            Register(username=user.username, password=user.password, role=user.role)
        )
        return User(username=created.username, role=created.role)


class RemoveOrchestrator(IV1Orchestrator[Accounts]):
    @IV1Orchestrator.step(__name__, "orchestrator.remove")
    def execute(self, user: RemoveInput) -> Removed:
        removed = self.service.remove(DeleteAccount(target=user.username, actor=user.actor_username))
        return Removed(removed=removed)


class LoginOrchestrator(IV1Orchestrator[Accounts]):
    @IV1Orchestrator.step(__name__, "orchestrator.login")
    def execute(self, credentials: LoginInput) -> Login:
        issued = self.service.login(
            Authenticate(username=credentials.username, password=credentials.password)
        )
        return Login(
            access_token=issued.token.get_secret_value(), token_type="bearer", expires_in=issued.lifetime
        )


class LogoutOrchestrator(IV1Orchestrator[Accounts]):
    @IV1Orchestrator.step(__name__, "orchestrator.logout")
    def execute(self, session: LogoutInput) -> Logout:
        self.service.logout(EndSession(digest=session.session, external_expiry=session.external_expiry))
        return Logout(status="signed out")


class IdentityOrchestrator(IV1Orchestrator[Accounts]):
    @IV1Orchestrator.step(__name__, "orchestrator.me")
    def execute(self, actor: ProfileInput) -> User:
        profile = self.service.profile(AccountProfile(username=actor.username, role=actor.role))
        return User(username=profile.username, role=profile.role)
