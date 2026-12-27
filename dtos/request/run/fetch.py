from uuid import UUID

from constants.warehouse import WarehouseLimit
from dtos.request.run.abstraction import IRunRequestDTO
from utilities.pydantic import IntegerField, URNField


class RunFetchQueryDTO(IRunRequestDTO):
    """The query part of a run read. Bound on its own, so that a wait too long is a 422."""

    wait_seconds: int = IntegerField(
        default=0,
        ge=0,
        le=WarehouseLimit.RUN_WAIT_SECONDS_MAX,
        description="Hold the answer until the run ends, for at most this long",
    )

    @property
    def entity(self) -> str:
        return "RunFetchQueryDTO"


class RunFetchRequestDTO(RunFetchQueryDTO):
    urn: UUID = URNField(description="The run")

    @property
    def entity(self) -> str:
        return "RunFetchRequestDTO"
