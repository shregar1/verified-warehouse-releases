from typing import Final

from constants.api.abstraction import IAPIConstant


class APIOperationKey(IAPIConstant):
    # The OpenAPI operation id of each API, under its name in APIDefinition.
    DOCUMENT_UPLOAD: Final[str] = "document_upload"
    DOCUMENT_METADATA: Final[str] = "document_metadata"
    PRODUCT_LIST: Final[str] = "product_list"
    PRODUCT_FETCH: Final[str] = "product_fetch"
    RELEASE_FETCH: Final[str] = "release_fetch"
    RUN_CREATE: Final[str] = "run_create"
    RUN_FETCH: Final[str] = "run_fetch"
    RUN_LIST: Final[str] = "run_list"
    MAINTENANCE_CREATE: Final[str] = "maintenance_create"

    @property
    def entity(self) -> str:
        return "APIOperationKey"
