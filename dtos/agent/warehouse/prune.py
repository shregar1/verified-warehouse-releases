from pydantic import Field

from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO
from dtos.warehouse.abstraction import ArtifactID, ReleaseID

# The tasks of the janitor.


class PruneTaskDTO(IWarehouseAgentDTO):
    run_urn: str = Field(min_length=1)

    @property
    def entity(self) -> str:
        return "PruneTaskDTO"


class PruneResultDTO(IWarehouseAgentDTO):
    """The artifact tables that were dropped and the releases that were retired."""

    tables: tuple[ArtifactID, ...]
    releases: tuple[ReleaseID, ...]

    @property
    def entity(self) -> str:
        return "PruneResultDTO"


class BackupTaskDTO(IWarehouseAgentDTO):
    run_urn: str = Field(min_length=1)

    @property
    def entity(self) -> str:
        return "BackupTaskDTO"


class BackupResultDTO(IWarehouseAgentDTO):
    """The verified copy of the database and its size."""

    path: str = Field(min_length=1)
    bytes: int = Field(ge=0)

    @property
    def entity(self) -> str:
        return "BackupResultDTO"
