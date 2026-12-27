from pydantic import Field

from constants.warehouse import RunKind, RunStatus, WarehouseLimit
from dtos.request.page import IPageRequestDTO
from dtos.request.run.abstraction import IRunRequestDTO
from utilities.pydantic import EnumField


class RunListRequestDTO(IPageRequestDTO, IRunRequestDTO):
    """A page of runs, newest first."""

    offset: int = Field(
        default=0,
        ge=0,
        le=WarehouseLimit.RUN_LIST_OFFSET_MAX,
        description="Records to skip before the first one returned",
    )
    status: str | None = EnumField(RunStatus, default=None, description="Only runs with this status")
    kind: str | None = EnumField(RunKind, default=None, description="Only runs of this kind")

    @property
    def entity(self) -> str:
        return "RunListRequestDTO"
