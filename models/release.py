from dataclasses import dataclass
from types import MappingProxyType

from models.abstraction import IModel


@dataclass(frozen=True)
class Release(IModel):
    id: str | None
    artifacts: MappingProxyType


@dataclass(frozen=True)
class Candidate(IModel):
    base_id: str | None
    artifacts: MappingProxyType
