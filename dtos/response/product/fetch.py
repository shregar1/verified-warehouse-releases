from typing import Any

from pydantic import ConfigDict

from dtos.response.product.abstraction import IProductResponseDTO
from dtos.warehouse.product import ColumnDTO
from utilities.pydantic import CountField, ListField, SequenceField, StringField


class ProductFetchResponseDTO(IProductResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "Rows of one product from one release."})

    release: str = StringField.output(description="Release the rows come from")
    sequence: int = SequenceField.output(description="Number of that release")
    artifact: str = StringField.output(description="Artifact the rows come from")
    row_count: int = CountField.output(description="Rows the product holds")
    columns: list[ColumnDTO] = ListField.output(description="Columns, in the order of the row values")
    rows: list[list[Any]] = ListField.output(
        description="Rows in a fixed order. Decimals, dates, times and bytes are text."
    )
    limit: int = CountField.output(description="Most rows asked for")
    offset: int = CountField.output(description="Rows skipped before the first one")

    @property
    def entity(self) -> str:
        return "ProductFetchResponseDTO"
