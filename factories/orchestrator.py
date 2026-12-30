from types import MappingProxyType

from dependencies.services import accounts, releases
from factories.abstraction import IFactory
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


class OrchestratorFactory(IFactory):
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
    @IFactory.step(__name__, "orchestrator.get_instance")
    def get_instance(cls, key, *services):
        orchestrator, *dependencies = cls.registry[key]
        if len(services) != len(dependencies):
            raise ValueError(f"Incorrect service count for {key}")
        return orchestrator(*services)
