from pydantic import Field

from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO
from dtos.warehouse.abstraction import ArtifactID, ProductName


class CertifyTaskDTO(IWarehouseAgentDTO):
    """Verify a staged artifact of a product. Who built it is read from the artifact's own row."""

    run_urn: str = Field(min_length=1)
    product: ProductName
    artifact_id: ArtifactID

    @property
    def entity(self) -> str:
        return "CertifyTaskDTO"
