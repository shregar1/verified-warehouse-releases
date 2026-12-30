from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Release:
    id: str | None
    artifacts: MappingProxyType


@dataclass(frozen=True)
class Candidate:
    base_id: str | None
    artifacts: MappingProxyType
