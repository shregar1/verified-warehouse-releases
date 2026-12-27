from pydantic import Field

from dtos.warehouse.abstraction import IWarehouseDTO


class PrincipalDTO(IWarehouseDTO):
    """Who asks: the signed-in subject, its user type, the agent it works through and its squads.

    The user type and the squads come from the token. The entitlement rules refuse what they do not
    know, so they are not limited here.
    """

    subject: str = Field(min_length=1)
    user_type: str
    agent: str | None = None
    squads: frozenset[str] = frozenset()

    @property
    def entity(self) -> str:
        return "PrincipalDTO"
