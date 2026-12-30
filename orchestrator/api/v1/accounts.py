from abstractions.abstraction import ILayer
from abstractions.orchestrator import OrchestratorLayer
from dtos.request.accounts import Credentials, NewUser, Username
from models.identity import Identity
from services.accounts import Accounts


class CreateOrchestrator(OrchestratorLayer[Accounts]):
    @ILayer.step(__name__, "orchestrator.create")
    def execute(self, user: NewUser):
        return self.service.create(user)


class RemoveOrchestrator(OrchestratorLayer[Accounts]):
    @ILayer.step(__name__, "orchestrator.remove")
    def execute(self, username: Username, identity: Identity):
        return self.service.remove(username, identity)


class LoginOrchestrator(OrchestratorLayer[Accounts]):
    @ILayer.step(__name__, "orchestrator.login")
    def execute(self, credentials: Credentials):
        return self.service.login(credentials)


class LogoutOrchestrator(OrchestratorLayer[Accounts]):
    @ILayer.step(__name__, "orchestrator.logout")
    def execute(self, identity: Identity):
        return self.service.logout(identity)


class IdentityOrchestrator(OrchestratorLayer[Accounts]):
    @ILayer.step(__name__, "orchestrator.me")
    def execute(self, identity: Identity):
        return self.service.profile(identity)
