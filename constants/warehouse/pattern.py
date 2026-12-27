from typing import Final

from constants.abstraction import IConstant


class WarehousePattern(IConstant):
    RELEASE_ID: Final[str] = r"^[0-9a-f]{32}$"
    # The only identifiers that are ever placed in SQL text.
    ARTIFACT_ID: Final[str] = r"^artifact_[0-9a-f]{32}$"
    CONTRACT: Final[str] = r"^[0-9a-f]{64}$"
    # A data product, or one of its grain columns.
    NAME: Final[str] = r"^[a-z_][a-z0-9_]*$"
    # A memory limit that DuckDB accepts, such as 8GB or 512 MiB. Read without regard to case.
    MEMORY_LIMIT: Final[str] = r"^(\d+(?:\.\d*)?|\.\d+)\s*[KMGT](?:i?B)?$"
    MOTHERDUCK_DATABASE: Final[str] = r"^md:[A-Za-z0-9_][A-Za-z0-9_-]*$"
    # The start of a name with a scheme, such as motherduck: or https:, which is not a file path.
    SCHEME: Final[str] = r"^[A-Za-z][A-Za-z0-9+.-]+:"

    @property
    def entity(self) -> str:
        return "WarehousePattern"
