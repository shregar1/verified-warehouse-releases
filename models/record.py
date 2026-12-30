"""Storage-only fields. Request URNs belong to the trace, not to the row.

Import Record from models.record.

Class:
    Record: Represent the stored fields of a record record.

Method:
    None.

Var:
    None.

Example:
    >>> from models.record import Record
    >>> callable(Record.timestamps)
    True
"""
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, JsonValue, model_validator

from models.abstraction import IModel


class Record(BaseModel, IModel):
    """Represent the stored fields of a record record.

    Attributes:
        urn (UUID): Stable resource or transaction identifier.
        created_at (datetime): Time the record was created.
        updated_at (datetime): Time the record last changed.
        is_deleted (bool): Whether the record has been logically deleted.
        metadata (dict[str, JsonValue]): Additional properties stored with the record.

    Methods:
        timestamps() (Any): Return timestamps for Record.
        document() (dict): Return document for Record.

    Example:
        >>> from models.record import Record
        >>> callable(Record.timestamps)
        True
    """
    urn: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda data: data["created_at"])
    is_deleted: bool = False
    metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def timestamps(self):
        """Return timestamps for Record.

        Args:
            None.

        Returns:
            Any: Self returned to the caller.

        Raises:
            ValueError: Timestamps require a timezone.
        """
        if self.created_at.tzinfo is None or self.updated_at.tzinfo is None:
            raise ValueError("Timestamps require a timezone")
        return self

    def document(self):
        """Return document for Record.

        Args:
            None.

        Returns:
            dict: Document result for Record.

        Raises:
            None.
        """
        return {**self.model_dump(), "urn": str(self.urn)}
