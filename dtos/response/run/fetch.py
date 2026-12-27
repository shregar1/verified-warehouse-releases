from datetime import datetime

from pydantic import ConfigDict

from dtos.response.run.abstraction import IRunResponseDTO
from utilities.pydantic import BooleanField, CountField, DateTimeField, ListField, StringField, URNField


class RunProductResponseDTO(IRunResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "What a run did for one product."})

    product: str = StringField.output(description="The product", examples=["daily_region_sales"])
    action: str = StringField.output(description="PLANNED, BUILT or REUSED", examples=["BUILT"])
    artifact: str | None = StringField.output(default=None, description="Artifact built or kept")

    @property
    def entity(self) -> str:
        return "RunProductResponseDTO"


class RunResponseDTO(IRunResponseDTO):
    """A run, as RUN_CREATE, RUN_FETCH and RUN_LIST answer it."""

    model_config = ConfigDict(json_schema_extra={"description": "A release or maintenance run."})

    urn: str = URNField.output(description="The run")
    kind: str = StringField.output(description="RELEASE, PRUNE, BACKUP or INTEGRITY", examples=["RELEASE"])
    status: str = StringField.output(
        description="RUNNING, then PUBLISHED, UNCHANGED, SUCCEEDED or FAILED", examples=["PUBLISHED"]
    )
    products: list[str] = ListField.output(description="Products asked for. Empty means all of them.")
    force: bool = BooleanField.output(description="Whether a rebuild was forced")
    base: str | None = StringField.output(default=None, description="Release the run started from")
    release: str | None = StringField.output(default=None, description="Release the run published")
    error_code: str | None = StringField.output(default=None, description="Why a failed run failed")
    attempts: int = CountField.output(description="Times the release was built")
    created_at: datetime = DateTimeField(description="When the run was accepted")
    finished_at: datetime | None = DateTimeField(default=None, description="When it ended")
    actions: list[RunProductResponseDTO] = ListField.output(
        default_factory=list, description="What the run did for each product"
    )
    detail: str | None = StringField.output(
        default=None, description="More about a failure. Shown to administrators only."
    )

    @property
    def entity(self) -> str:
        return "RunResponseDTO"
