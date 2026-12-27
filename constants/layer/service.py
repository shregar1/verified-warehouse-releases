from typing import Final

from constants.layer.abstraction import ILayerConstant


class Service(ILayerConstant):
    # Add each service here. The value is the name itself.
    UPLOAD: Final[str] = "UPLOAD"
    PRODUCT_LIST: Final[str] = "PRODUCT_LIST"
    PRODUCT_FETCH: Final[str] = "PRODUCT_FETCH"
    RELEASE_FETCH: Final[str] = "RELEASE_FETCH"
    RUN_CREATE: Final[str] = "RUN_CREATE"
    RUN_FETCH: Final[str] = "RUN_FETCH"
    RUN_LIST: Final[str] = "RUN_LIST"
    MAINTENANCE_CREATE: Final[str] = "MAINTENANCE_CREATE"
    ANTHROPIC_CLIENT_SERVICE: Final[str] = "ANTHROPIC_CLIENT_SERVICE"
    HEROGPU_CLIENT_SERVICE: Final[str] = "HEROGPU_CLIENT_SERVICE"
    OPENAI_CLIENT_SERVICE: Final[str] = "OPENAI_CLIENT_SERVICE"
    OPENROUTER_CLIENT_SERVICE: Final[str] = "OPENROUTER_CLIENT_SERVICE"
    VERCEL_CLIENT_SERVICE: Final[str] = "VERCEL_CLIENT_SERVICE"

    @property
    def entity(self) -> str:
        return type(self).__name__
