from dataclasses import dataclass

from services.accounts import Accounts
from services.releases import ReleaseService


@dataclass(frozen=True)
class Services:
    accounts: Accounts
    releases: ReleaseService

    @classmethod
    def build(cls, warehouse, clock):
        return cls(Accounts(f"{warehouse.path}.auth.sqlite3"), ReleaseService(warehouse, clock))
