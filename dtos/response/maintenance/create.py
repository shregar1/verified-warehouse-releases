from pydantic import ConfigDict

from dtos.response.maintenance.abstraction import IMaintenanceResponseDTO
from dtos.response.run.fetch import RunResponseDTO


class MaintenanceCreateResponseDTO(RunResponseDTO, IMaintenanceResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "The maintenance run that was accepted."})

    @property
    def entity(self) -> str:
        return "MaintenanceCreateResponseDTO"
