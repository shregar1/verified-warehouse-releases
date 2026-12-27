from datetime import datetime
from typing import Annotated

from pydantic import Field

from constants.warehouse import FailureCode, RunAction, RunKind, RunStatus, Squad, WarehouseLimit
from dtos.middleware.field import one_of
from dtos.warehouse.abstraction import ArtifactID, IWarehouseDTO, ProductName, ReleaseID

SquadName = Annotated[str, one_of(Squad)]


class RunProductDTO(IWarehouseDTO):
    """What a release run was asked to do, and did, for one product."""

    product: ProductName
    product_squad: SquadName
    requested: bool
    requester_is_admin: bool
    requester_squad: SquadName | None = None
    action: Annotated[str, one_of(RunAction)] = RunAction.PLANNED
    artifact_id: ArtifactID | None = None

    @property
    def entity(self) -> str:
        return "RunProductDTO"


class RunDTO(IWarehouseDTO):
    """A journal row of a release or maintenance run. Timestamps are naive UTC."""

    urn: str = Field(min_length=1)
    kind: Annotated[str, one_of(RunKind)]
    status: Annotated[str, one_of(RunStatus)]
    requested_by: str
    requester_type: str
    agent: str | None = None
    squad: SquadName | None = None
    products: tuple[ProductName, ...] = ()
    force: bool = False
    request_key: str | None = None
    request_digest: str | None = None
    boot_id: str
    base_id: ReleaseID | None = None
    release_id: ReleaseID | None = None
    attempts: int = Field(default=0, ge=0)
    error_code: Annotated[str, one_of(FailureCode)] | None = None
    detail: str | None = Field(default=None, max_length=WarehouseLimit.RUN_DETAIL_CHARACTERS_MAX)
    created_at: datetime
    finished_at: datetime | None = None
    run_products: tuple[RunProductDTO, ...] = ()

    @property
    def entity(self) -> str:
        return "RunDTO"
