from datetime import datetime

from pydantic import Field

from dtos.warehouse.abstraction import ArtifactID, ContractDigest, IWarehouseDTO, Manifest, ProductName

# Who built and who verified are recorded as given: the catalog's CHECKs decide what is allowed.


class ArtifactDTO(IWarehouseDTO):
    """An immutable artifact table and how it was built. inputs maps each dependency to its artifact."""

    id: ArtifactID
    product: ProductName
    product_squad: str
    builder_squad: str
    built_by: str
    source_id: str
    contract: ContractDigest
    engine: str
    inputs: Manifest
    run_urn: str
    build_ms: int = Field(ge=0)
    created_at: datetime
    dropped_at: datetime | None = None

    @property
    def entity(self) -> str:
        return "ArtifactDTO"


class EvidenceDTO(IWarehouseDTO):
    """What the verifier recorded for one artifact."""

    artifact_id: ArtifactID
    product: ProductName
    source_id: str
    contract: ContractDigest
    engine: str
    built_by: str
    verified_by: str
    schema_ok: bool
    grain_ok: bool
    reconciled: bool
    row_count: int = Field(ge=0)
    fingerprint: str
    run_urn: str
    verified_at: datetime

    @property
    def entity(self) -> str:
        return "EvidenceDTO"
