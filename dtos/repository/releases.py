from dataclasses import dataclass

from dtos.repository.abstraction import IRepositoryDTO
from models.release import Release


class ReplayKey(IRepositoryDTO):
    scope_hash: str
    request_hash: str


@dataclass(frozen=True, slots=True)
class StoredReplay:
    request_hash: str
    release: Release
