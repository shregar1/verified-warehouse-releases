from typing import Final

from constants.layer.abstraction import ILayerConstant


class Repository(ILayerConstant):
    # Add each repository here. The value is the name itself.
    UPLOAD: Final[str] = "UPLOAD"
    BLACKLIST: Final[str] = "BLACKLIST"
    # One repository for each kind of warehouse record it writes, and one for pinned reads.
    WAREHOUSE_SOURCE: Final[str] = "WAREHOUSE_SOURCE"
    WAREHOUSE_ARTIFACT: Final[str] = "WAREHOUSE_ARTIFACT"
    WAREHOUSE_EVIDENCE: Final[str] = "WAREHOUSE_EVIDENCE"
    WAREHOUSE_RELEASE: Final[str] = "WAREHOUSE_RELEASE"
    WAREHOUSE_RUN: Final[str] = "WAREHOUSE_RUN"
    WAREHOUSE_PRUNE: Final[str] = "WAREHOUSE_PRUNE"
    WAREHOUSE_READER: Final[str] = "WAREHOUSE_READER"

    @property
    def entity(self) -> str:
        return type(self).__name__
