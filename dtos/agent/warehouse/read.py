import math
from collections.abc import Mapping
from datetime import date, time
from decimal import Decimal
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import AfterValidator, Field, model_validator

from constants.warehouse import WarehouseLimit
from dtos.agent.warehouse.abstraction import IWarehouseAgentDTO
from dtos.warehouse.abstraction import ArtifactID, ProductName, ReleaseID
from dtos.warehouse.product import ColumnDTO


def json_value(value: Any) -> Any:
    """A value of a DuckDB row in the form JSON carries it, the same on every call.

    A decimal is its plain string form, a date, time or timestamp is ISO 8601, bytes are
    hexadecimal, and a float that JSON has no number for is its text. NULL, booleans, integers,
    finite floats and strings pass unchanged. Lists, structs and maps are converted item by item.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, time)):  # A datetime is a date.
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {str(json_value(key)): json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    raise TypeError(f"A value of type {type(value).__name__} cannot be served")


def _json_rows(rows: tuple[tuple[Any, ...], ...]) -> tuple[tuple[Any, ...], ...]:
    return tuple(tuple(json_value(value) for value in row) for row in rows)


# The rows of a read, converted as the DTO is made.
Rows = Annotated[tuple[tuple[Any, ...], ...], AfterValidator(_json_rows)]


class ReadTaskDTO(IWarehouseAgentDTO):
    """Read a window of one product from a release, the active one when release_id is None."""

    product: ProductName
    release_id: ReleaseID | None = None
    limit: int = Field(default=WarehouseLimit.READ_ROWS_DEFAULT, ge=1, le=WarehouseLimit.READ_ROWS_MAX)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _within_window(self) -> Self:
        if self.offset + self.limit > WarehouseLimit.READ_WINDOW_MAX:
            raise ValueError(f"offset plus limit cannot exceed {WarehouseLimit.READ_WINDOW_MAX}")
        return self

    @property
    def entity(self) -> str:
        return "ReadTaskDTO"


class ReadResultDTO(IWarehouseAgentDTO):
    """One window of a product, every part of it from the same release."""

    product: ProductName
    release_id: ReleaseID
    sequence: int = Field(ge=1)
    artifact_id: ArtifactID
    row_count: int = Field(ge=0)
    columns: tuple[ColumnDTO, ...]
    rows: Rows
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)

    @property
    def entity(self) -> str:
        return "ReadResultDTO"
