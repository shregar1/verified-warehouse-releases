from typing import Annotated

from pydantic import Field

from constants.warehouse import RunStatus
from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO
from dtos.middleware.field import one_of
from dtos.warehouse.abstraction import ProductName
from dtos.warehouse.release import CandidateDTO, ReleaseDTO


class ReleaseTaskDTO(IWarehouseAgentDTO):
    """A whole release run. products are rebuilt with their consumers when force is set."""

    run_urn: str = Field(min_length=1)
    products: tuple[ProductName, ...]
    force: bool

    @property
    def entity(self) -> str:
        return "ReleaseTaskDTO"


class RunResultDTO(IWarehouseAgentDTO):
    """How a release run ended. release is the one it published, if any."""

    run_urn: str = Field(min_length=1)
    status: Annotated[str, one_of(RunStatus)]
    release: ReleaseDTO | None = None
    attempts: int = Field(ge=0)

    @property
    def entity(self) -> str:
        return "RunResultDTO"


class CandidateTaskDTO(IWarehouseAgentDTO):
    """Build a candidate on a base release, None before the first one."""

    run_urn: str = Field(min_length=1)
    base: ReleaseDTO | None
    products: tuple[ProductName, ...]
    force: bool

    @property
    def entity(self) -> str:
        return "CandidateTaskDTO"


class PublishTaskDTO(IWarehouseAgentDTO):
    candidate: CandidateDTO

    @property
    def entity(self) -> str:
        return "PublishTaskDTO"
