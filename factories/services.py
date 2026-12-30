from dataclasses import dataclass

from services.accounts import Accounts
from services.releases import ReleaseService


@dataclass(frozen=True)
class Services:
    accounts: Accounts
    releases: ReleaseService

    @classmethod
    def build(cls, warehouse, clock, blocked_users):
        return cls(Accounts(f"{warehouse.path}.auth.sqlite3", blocked_users), ReleaseService(warehouse, clock))
