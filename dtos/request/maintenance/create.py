from uuid import UUID

from constants.warehouse import MAINTENANCE_KINDS
from dtos.request.maintenance.abstraction import IMaintenanceRequestDTO
from utilities.pydantic import EnumField, URNField


class MaintenanceCreateRequestDTO(IMaintenanceRequestDTO):
    request_urn: UUID = URNField(
        description="A new UUID for this request. Sending it again with the same body returns the same run."
    )
    kind: str = EnumField(MAINTENANCE_KINDS, description="The maintenance to run")

    @property
    def entity(self) -> str:
        return "MaintenanceCreateRequestDTO"
