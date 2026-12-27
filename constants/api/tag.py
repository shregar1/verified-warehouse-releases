from typing import Final

from constants.api.abstraction import IAPIConstant


class APITag(IAPIConstant):
    DOCUMENT: Final[str] = "DOCUMENT"
    PRODUCT: Final[str] = "PRODUCT"
    RELEASE: Final[str] = "RELEASE"
    RUN: Final[str] = "RUN"
    MAINTENANCE: Final[str] = "MAINTENANCE"

    @property
    def entity(self) -> str:
        return "APITag"
