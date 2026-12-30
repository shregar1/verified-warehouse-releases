"""Select and construct orchestrator implementations.

Import OrchestratorFactory from factories.orchestrator. Resolve registered implementations through the corresponding dependency.

Class:
    OrchestratorFactory: Select and construct orchestrator implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.orchestrator import OrchestratorFactory
    >>> from inspect import signature
    >>> 'key' in signature(OrchestratorFactory.get_instance).parameters
    True
"""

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
    """Select and construct orchestrator implementations.

    Attributes:
        registry (MappingProxyType): Mapping from supported keys to their implementations.

    Methods:
        get_instance(key, *services) (Any): Construct the registered implementation with the resolved dependencies.

    Example:
        >>> from factories.orchestrator import OrchestratorFactory
        >>> from inspect import signature
        >>> 'key' in signature(OrchestratorFactory.get_instance).parameters
        True
    """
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
        """Construct the registered implementation with the resolved dependencies.

        Args:
            key (Any): Lookup key for the requested entry.
            services (tuple): Services.

        Returns:
            Any: New instance of the registered implementation.

        Raises:
            ValueError: Incorrect service count for key.
        """
        orchestrator, *dependencies = cls.registry[key]
        if len(services) != len(dependencies):
            raise ValueError(f"Incorrect service count for {key}")
        return orchestrator(*services)
