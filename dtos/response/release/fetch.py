from datetime import datetime

from pydantic import ConfigDict

from dtos.response.release.abstraction import IReleaseResponseDTO
from utilities.pydantic import DateTimeField, DictField, SequenceField, StringField


class ReleaseFetchResponseDTO(IReleaseResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "The active release."})

    id: str = StringField.output(description="The release")
    sequence: int = SequenceField.output(description="Number of the release, one more than the last")
    base: str | None = StringField.output(
        default=None, description="Release it replaced. Null for the first one."
    )
    published_at: datetime = DateTimeField(description="When it was published")
    artifacts: dict[str, str] = DictField.output(description="Artifact that holds each product")

    @property
    def entity(self) -> str:
        return "ReleaseFetchResponseDTO"
