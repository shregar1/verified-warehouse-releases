from pydantic import ConfigDict

from dtos.response.run.abstraction import IRunResponseDTO
from dtos.response.run.fetch import RunResponseDTO
from utilities.pydantic import CountField, ListField


class RunListResponseDTO(IRunResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "A page of runs, newest first."})

    runs: list[RunResponseDTO] = ListField.output(description="The runs")
    limit: int = CountField.output(description="Most runs asked for")
    offset: int = CountField.output(description="Runs skipped before the first one")

    @property
    def entity(self) -> str:
        return "RunListResponseDTO"
