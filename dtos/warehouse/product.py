from typing import Annotated

from pydantic import Field

from constants.warehouse import Squad
from dtos.middleware.field import one_of
from dtos.warehouse.abstraction import IWarehouseDTO, ProductName
from utilities.pydantic import StringField


class ProductDTO(IWarehouseDTO):
    """A declared data product.

    Its SQL names each dependency's artifact with a {dependency} placeholder. The reference query
    reads only the source tables, and the artifact must hold exactly its rows.
    """

    name: ProductName
    squad: Annotated[str, one_of(Squad)]
    dependencies: tuple[ProductName, ...]
    grain: tuple[ProductName, ...] = Field(min_length=1)
    sql: str = Field(min_length=1)
    reference: str = Field(min_length=1)

    @property
    def entity(self) -> str:
        return "ProductDTO"


class ColumnDTO(IWarehouseDTO):
    name: str = StringField.output(description="Name of the column", examples=["net"])
    type: str = StringField.output(description="Type of the column", examples=["DECIMAL(24,4)"])

    @property
    def entity(self) -> str:
        return "ColumnDTO"
