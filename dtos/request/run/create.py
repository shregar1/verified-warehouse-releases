from typing import Self
from uuid import UUID

from pydantic import StrictBool, model_validator

from constants.warehouse import WarehouseLimit
from dtos.request.run.abstraction import IRunRequestDTO
from dtos.warehouse.abstraction import ProductName
from utilities.pydantic import BooleanField, ListField, URNField


class RunCreateRequestDTO(IRunRequestDTO):
    """Ask for a release run. Whether each product is declared is checked against the registry."""

    request_urn: UUID = URNField(
        description="A new UUID for this request. Sending it again with the same body returns the same run."
    )
    products: list[ProductName] = ListField(
        default_factory=list,
        max_length=WarehouseLimit.RUN_PRODUCTS_MAX,
        description=(
            "Products to refresh, their consumers included. A current one is rebuilt only with force. "
            "Empty means all, which needs an administrator without an agent."
        ),
        examples=[["daily_region_sales"]],
    )
    force: StrictBool = BooleanField(
        default=False,
        description="Rebuild the products even if current. Needs an administrator without an agent.",
    )

    @model_validator(mode="after")
    def _names_each_product_once(self) -> Self:
        if len(set(self.products)) != len(self.products):
            raise ValueError("Name each product once")
        return self

    @property
    def entity(self) -> str:
        return "RunCreateRequestDTO"
