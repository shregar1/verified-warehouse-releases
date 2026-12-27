from pydantic import ConfigDict

from dtos.response.product.abstraction import IProductResponseDTO
from utilities.pydantic import ListField, StringField


class ProductSummaryDTO(IProductResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "One data product."})

    name: str = StringField.output(description="Name of the product", examples=["daily_region_sales"])
    squad: str = StringField.output(description="Squad that owns it", examples=["SALES"])
    dependencies: list[str] = ListField.output(
        description="Products it is built from", examples=[["line_financials"]]
    )
    grain: list[str] = ListField.output(
        description="Columns that identify a row", examples=[["order_date", "region"]]
    )
    artifact: str | None = StringField.output(
        default=None,
        description="Artifact that holds it in the active release. Null if that release lacks it.",
    )

    @property
    def entity(self) -> str:
        return "ProductSummaryDTO"


class ProductListResponseDTO(IProductResponseDTO):
    model_config = ConfigDict(json_schema_extra={"description": "Every declared data product."})

    products: list[ProductSummaryDTO] = ListField.output(description="The products")

    @property
    def entity(self) -> str:
        return "ProductListResponseDTO"
