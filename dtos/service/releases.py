from dataclasses import dataclass

from dtos.repository.releases import ReplayKey
from dtos.service.abstraction import IServiceDTO
from models.release import Release


class ProductQuery(IServiceDTO):
    name: str


class RefreshCommand(IServiceDTO):
    products: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RefreshClaim:
    key: ReplayKey | None = None
    previous: Release | None = None
