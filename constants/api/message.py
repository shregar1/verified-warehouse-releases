from typing import Final

from constants.api.abstraction import IAPIConstant


class APIMessage(IAPIConstant):
    DOCUMENT_UPLOADED: Final[str] = "Document uploaded"
    PRODUCT_LISTED: Final[str] = "Data products listed"
    PRODUCT_FETCHED: Final[str] = "Product rows retrieved"
    RELEASE_FETCHED: Final[str] = "Active release retrieved"
    RUN_CREATED: Final[str] = "Release run accepted"
    RUN_FETCHED: Final[str] = "Run retrieved"
    RUN_LISTED: Final[str] = "Runs listed"
    MAINTENANCE_CREATED: Final[str] = "Maintenance run accepted"

    @property
    def entity(self) -> str:
        return "APIMessage"
