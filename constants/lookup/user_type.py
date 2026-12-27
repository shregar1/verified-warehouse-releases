from typing import Final

from constants.lookup.abstraction import ILookupConstant


class UserType(ILookupConstant):
    ADMIN: Final[str] = "ADMIN"
    # Works in the squads named by the squads claim of the token.
    ENGINEER: Final[str] = "ENGINEER"
    # Reads products and releases, and cannot start runs.
    ANALYST: Final[str] = "ANALYST"

    @property
    def entity(self) -> str:
        return "UserType"
