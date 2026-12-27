from pydantic import Field

from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO
from dtos.warehouse.abstraction import ArtifactID, Manifest, ProductName


class BuildTaskDTO(IWarehouseAgentDTO):
    """Build one product. inputs maps each of its dependencies to the artifact to read."""

    run_urn: str = Field(min_length=1)
    product: ProductName
    inputs: Manifest
    source_id: str = Field(min_length=1)

    @property
    def entity(self) -> str:
        return "BuildTaskDTO"


class BuildResultDTO(IWarehouseAgentDTO):
    product: ProductName
    artifact_id: ArtifactID
    rows: int = Field(ge=0)
    build_ms: int = Field(ge=0)

    @property
    def entity(self) -> str:
        return "BuildResultDTO"
