"""Storage-only fields. Request URNs belong to the trace, not to the row."""
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, JsonValue, model_validator

from models.abstraction import IModel


class Record(BaseModel, IModel):
    urn: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda data: data["created_at"])
    is_deleted: bool = False
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def timestamps(self):
        if self.created_at.tzinfo is None or self.updated_at.tzinfo is None:
            raise ValueError("Timestamps require a timezone")
        return self

    def document(self):
        return {**self.model_dump(), "urn": str(self.urn)}
