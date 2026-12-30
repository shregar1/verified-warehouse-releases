from types import MappingProxyType

from abstractions.abstraction import ILayer
from dependencies.services import accounts, releases
from orchestrator.api.v1.accounts import (
    CreateOrchestrator,
    IdentityOrchestrator,
    LoginOrchestrator,
    LogoutOrchestrator,
    RemoveOrchestrator,
)
from orchestrator.api.v1.releases import (
    HealthOrchestrator,
    ProductOrchestrator,
    ProductsOrchestrator,
    RefreshOrchestrator,
    ReleaseOrchestrator,
)


class OrchestratorFactory(ILayer):
    registry = MappingProxyType(
        {
            "create": (CreateOrchestrator, accounts),
            "remove": (RemoveOrchestrator, accounts),
            "login": (LoginOrchestrator, accounts),
            "logout": (LogoutOrchestrator, accounts),
            "me": (IdentityOrchestrator, accounts),
            "health": (HealthOrchestrator, releases),
            "release": (ReleaseOrchestrator, releases),
            "products": (ProductsOrchestrator, releases),
            "product": (ProductOrchestrator, releases),
            "refresh": (RefreshOrchestrator, releases),
        }
    )

    @classmethod
    @ILayer.step(__name__, "orchestrator.get_instance")
    def get_instance(cls, key, service):
        orchestrator, _ = cls.registry[key]
        return orchestrator(service)
