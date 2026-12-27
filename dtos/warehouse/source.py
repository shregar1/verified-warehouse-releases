from datetime import datetime
from typing import Annotated

from pydantic import Field

from constants.warehouse import SourceKind
from dtos.middleware.field import one_of
from dtos.warehouse.abstraction import IWarehouseDTO


class SourceDTO(IWarehouseDTO):
    """The snapshot of the source tables that the artifacts are built from."""

    id: str = Field(min_length=1)
    kind: Annotated[str, one_of(SourceKind)]
    scale: float = Field(gt=0, allow_inf_nan=False)
    created_at: datetime

    @property
    def entity(self) -> str:
        return "SourceDTO"
