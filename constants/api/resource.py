from typing import Final

from constants.api.abstraction import IAPIConstant


class APIResource(IAPIConstant):
    # What the API is about: the first part of a path, or the one after the user.
    DOCUMENT: Final[str] = "document"
    PRODUCT: Final[str] = "product"
    RELEASE: Final[str] = "release"
    RUN: Final[str] = "run"
    MAINTENANCE: Final[str] = "maintenance"

    @property
    def entity(self) -> str:
        return "APIResource"
