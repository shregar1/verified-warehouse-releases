from typing import Final

from constants.api.abstraction import IAPIConstant
from constants.warehouse import WarehouseLimit
from dtos.middleware.description import APIDescriptionDTO


class ProductDescription(IAPIConstant):
    PRODUCT_LIST: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Lists every data product with the squad that owns it, the products it is built from, the "
            "columns that identify a row and the artifact that holds it in the active release."
        ),
        use_when="The user wants to know which data products exist, who owns them or how they depend.",
        avoid_when="The user wants the rows of a product. Read the product instead.",
        result="One entry for each declared product. The artifact is null if the active release lacks it.",
    )
    PRODUCT_FETCH: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Reads rows of one data product from a verified release, with its columns and row count, in "
            "the same order on every call."
        ),
        use_when="The user wants to look at, check or analyse the data of one product.",
        avoid_when="The user only needs the list of products or the artifacts of a release.",
        before=(
            "Take the name from the product list. To page through one release, send back the release id "
            "of the first answer."
        ),
        result=(
            f"The release, the artifact, the row count, the columns and up to {WarehouseLimit.READ_ROWS_MAX} "
            f"rows. Only the first {WarehouseLimit.READ_WINDOW_MAX} rows of a product can be read, even if "
            "its row count is larger. Decimals, dates and times come as text so that no precision is lost."
        ),
    )

    @property
    def entity(self) -> str:
        return "ProductDescription"
