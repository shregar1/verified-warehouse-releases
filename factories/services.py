from dataclasses import dataclass

from factories.abstraction import IFactory
from services.accounts import Accounts
from services.releases import ReleaseService


@dataclass(frozen=True)
class Services(IFactory):
    accounts: Accounts
    releases: ReleaseService

    @classmethod
    @IFactory.step(__name__, "services.build")
    def build(cls, warehouse, clock, blocked_users, stores, factory, products):
        path = f"{warehouse.path}.auth.sqlite3"
        return cls(
            Accounts(path, blocked_users, stores, repository_factory=factory),
            ReleaseService(warehouse, clock, product_binding=products),
        )
