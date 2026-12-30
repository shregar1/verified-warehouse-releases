from dataclasses import dataclass

from abstractions.abstraction import ILayer
from constants.model import Model
from dependencies.repository import RepositoryDependency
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
        accounts = RepositoryDependency(Model.IDENTITY).resolve(factory, path=path)
        return cls(
            Accounts(path, blocked_users, stores, repository=accounts),
            ReleaseService(warehouse, clock, product_repository=products),
        )
