from datetime import datetime

from pydantic import Field

from dtos.warehouse.abstraction import IWarehouseDTO, Manifest, ReleaseID


class ReleaseDTO(IWarehouseDTO):
    """A published, immutable manifest. base_id is the release it replaced, None for the first."""

    id: ReleaseID
    sequence: int = Field(ge=1)
    artifacts: Manifest
    base_id: ReleaseID | None = None
    published_at: datetime

    @property
    def entity(self) -> str:
        return "ReleaseDTO"


class CandidateDTO(IWarehouseDTO):
    """A manifest built on a base release and not yet published."""

    run_urn: str = Field(min_length=1)
    base_id: ReleaseID | None
    artifacts: Manifest

    @property
    def entity(self) -> str:
        return "CandidateDTO"
