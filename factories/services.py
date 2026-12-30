from dataclasses import dataclass

from abstractions.abstraction import ILayer
from services.accounts import Accounts
from services.releases import ReleaseService


@dataclass(frozen=True)
class Services(ILayer):
    accounts: Accounts
    releases: ReleaseService

    @classmethod
    @ILayer.step(__name__, "services.build")
    def build(cls, warehouse, clock, blocked_users, stores, factory, products):
        path = f"{warehouse.path}.auth.sqlite3"
        return cls(
            Accounts(path, blocked_users, stores, repository_factory=factory),
            ReleaseService(warehouse, clock, product_binding=products),
        )
