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
    """One set of admission limits and backend clients per application."""

    accounts: Accounts
    releases: ReleaseService
    credentials: CredentialsPolicy
    security: SecurityService

    @classmethod
    @IFactory.step(__name__, "services.build")
    def build(cls, warehouse, clock, blocked_users, stores, factory, products):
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
        if key not in self.registry:
            raise KeyError(key)
        return getattr(self, key)

    registry = frozenset({"accounts", "releases", "credentials", "security"})
