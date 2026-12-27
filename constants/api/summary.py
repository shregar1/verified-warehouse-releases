from typing import Final

from constants.api.abstraction import IAPIConstant


class APISummary(IAPIConstant):
    DOCUMENT_UPLOAD: Final[str] = "Upload a document"
    DOCUMENT_METADATA: Final[str] = "Read document metadata"
    PRODUCT_LIST: Final[str] = "List data products"
    PRODUCT_FETCH: Final[str] = "Read rows of a data product"
    RELEASE_FETCH: Final[str] = "Read the active release"
    RUN_CREATE: Final[str] = "Start a release run"
    RUN_FETCH: Final[str] = "Read a run"
    RUN_LIST: Final[str] = "List runs"
    MAINTENANCE_CREATE: Final[str] = "Start a maintenance run"

    @property
    def entity(self) -> str:
        return "APISummary"
