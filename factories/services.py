"""One set of admission limits and backend clients per application.

Import ServiceFactory from factories.services. Resolve registered implementations through the corresponding dependency.

Class:
    ServiceFactory: One set of admission limits and backend clients per application.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.services import ServiceFactory
    >>> from inspect import signature
    >>> 'warehouse' in signature(ServiceFactory.build).parameters
    True
"""

from dataclasses import dataclass

from constants.model import Model
from dependencies.repository import RepositoryBinding
from factories.abstraction import IFactory
from services.accounts import Accounts
from services.credentials import CredentialsPolicy
from services.releases import ReleaseService
from services.security import SecurityService


@dataclass(frozen=True)
class ServiceFactory(IFactory):
    """One set of admission limits and backend clients per application.

    Attributes:
        accounts (Accounts): Accounts.
        releases (ReleaseService): Injected release service.
        credentials (CredentialsPolicy): Authentication material for the account.
        security (SecurityService): Injected security service.
        registry (frozenset): Mapping from supported keys to their implementations.

    Methods:
        build(warehouse, clock, blocked_users, stores, factory, products) (Any): Construct the application services with their shared dependencies.
        get_instance(key) (Any): Construct the registered implementation with the resolved dependencies.

    Example:
        >>> from factories.services import ServiceFactory
        >>> from inspect import signature
        >>> 'warehouse' in signature(ServiceFactory.build).parameters
        True
    """

    accounts: Accounts
    releases: ReleaseService
    credentials: CredentialsPolicy
    security: SecurityService

    @classmethod
    @IFactory.step(__name__, "services.build")
    def build(cls, warehouse, clock, blocked_users, stores, factory, products):
        """Construct the application services with their shared dependencies.

        Args:
            warehouse (Warehouse): Owner of the warehouse connection and publication state.
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            blocked_users (Any): Blocked users.
            stores (Any): Stores.
            factory (Any): Factory used to construct the requested implementation.
            products (Iterable[str]): Product names or definitions involved in the operation.

        Returns:
            Any: Build result for ServiceFactory.

        Raises:
            None.
        """
        path = f"{warehouse.path}.auth.sqlite3"
        identity = RepositoryBinding(Model.IDENTITY, factory, path=path, initialize=False)
        return cls(
            Accounts(path, blocked_users, stores, repository_binding=identity),
            ReleaseService(warehouse, clock, product_binding=products),
            CredentialsPolicy(),
            SecurityService(stores),
        )

    @IFactory.step(__name__, "service.get_instance")
    def get_instance(self, key):
        """Construct the registered implementation with the resolved dependencies.

        Args:
            key (Any): Lookup key for the requested entry.

        Returns:
            Any: New instance of the registered implementation.

        Raises:
            KeyError: When key not in self.registry evaluates to true.
        """
        if key not in self.registry:
            raise KeyError(key)
        return getattr(self, key)

    registry = frozenset({"accounts", "releases", "credentials", "security"})
