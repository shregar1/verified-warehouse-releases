from dataclasses import dataclass

from dtos.abstraction import IDTO
from dtos.repository.releases import ReplayKey
from models.release import Release


class ProductQuery(IDTO):
    name: str


class RefreshCommand(IDTO):
    products: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RefreshClaim:
    key: ReplayKey | None = None
    previous: Release | None = None
