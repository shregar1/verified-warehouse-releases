from dataclasses import dataclass

from dtos.abstraction import IDTO
from models.release import Release


class ReplayKey(IDTO):
    scope_hash: str
    request_hash: str


@dataclass(frozen=True, slots=True)
class StoredReplay:
    request_hash: str
    release: Release
