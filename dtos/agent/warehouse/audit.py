from pydantic import Field

from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO


class AuditTaskDTO(IWarehouseAgentDTO):
    run_urn: str = Field(min_length=1)

    @property
    def entity(self) -> str:
        return "AuditTaskDTO"


class AuditResultDTO(IWarehouseAgentDTO):
    """What the integrity check found wrong with the active release. Empty when all is well."""

    faults: tuple[str, ...]

    @property
    def entity(self) -> str:
        return "AuditResultDTO"
