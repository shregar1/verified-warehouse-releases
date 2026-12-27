from collections.abc import Collection
from typing import Final

from constants.exception import ExceptionMessage
from constants.layer.agent import Agent
from constants.lookup.user_type import UserType
from constants.warehouse import SQUAD_BUILDER
from constants.warehouse.product import PRODUCTS
from dtos.warehouse.principal import PrincipalDTO
from exceptions.app.warehouse.errors import ForceForbiddenError, SquadForbiddenError
from exceptions.http import ForbiddenException, UnprocessableEntityException
from utilities.warehouse.abstraction import IWarehouseUtility

# The one squad that each builder agent works for.
_AGENT_SQUAD: Final[dict[str, str]] = {agent: squad for squad, agent in SQUAD_BUILDER.items()}


class EntitlementUtility(IWarehouseUtility):
    """What a person may do in the warehouse, alone or through an agent.

    An agent only narrows what its person may do. A builder agent stays with its own squad, the analyst
    agent only reads, and nothing done through an agent is an administrator's privilege. A user type or
    an agent that the rules do not know is refused.
    """

    def authorise_read(self, principal: PrincipalDTO) -> None:
        """Products and releases are for every user type, directly or through an external agent."""
        if principal.user_type not in (UserType.ADMIN, UserType.ENGINEER, UserType.ANALYST):
            raise ForbiddenException(ExceptionMessage.FORBIDDEN)
        if principal.agent not in (None, Agent.ANALYST, *_AGENT_SQUAD):
            raise ForbiddenException(ExceptionMessage.FORBIDDEN)

    def authorise(self, principal: PrincipalDTO, products: Collection[str], force: bool) -> str | None:
        """Check a request for a release run of products, empty for every declared one.

        Only an administrator without an agent may force a rebuild, name no product or name products of
        several squads. Everyone else names products of exactly one squad, which the person works in and
        the agent builds for; an administrator works in every squad. The descendants of a product are
        rebuilt by their own squads and are not checked here.

        Returns the squad of the run, whose engineers and builder agent may read it: the squad of the
        named products, or None for an administrator without an agent, whose run only administrators see.

        A product that is not declared raises UnprocessableEntityException, answered 422 and not 404,
        because its name comes from the body of the request.
        """
        agent_squad = self._squad_of_run_agent(principal)
        unrestricted = principal.user_type == UserType.ADMIN and principal.agent is None
        if force and not unrestricted:
            raise ForceForbiddenError()
        owners = {self._owner(name) for name in products}
        if unrestricted:
            return None
        if len(owners) != 1:
            raise SquadForbiddenError("Name products of exactly one squad")
        (squad,) = owners
        if agent_squad is not None and squad != agent_squad:
            raise SquadForbiddenError(f"The agent does not build for {squad}")
        if principal.user_type != UserType.ADMIN and squad not in principal.squads:
            raise SquadForbiddenError(f"The caller does not work in {squad}")
        return squad

    def visible_squads(self, principal: PrincipalDTO) -> frozenset[str] | None:
        """The squads whose runs the principal may read and list.

        None means every run. A set, which may be empty, means only the runs of those squads, so a run
        that belongs to no squad is then hidden.
        """
        agent_squad = self._squad_of_run_agent(principal)
        if principal.user_type == UserType.ADMIN:
            return None if agent_squad is None else frozenset({agent_squad})
        squads = principal.squads.intersection(SQUAD_BUILDER)
        return squads if agent_squad is None else squads & {agent_squad}

    def authorise_maintenance(self, principal: PrincipalDTO) -> None:
        """Maintenance is for an administrator, and never through an agent."""
        if principal.user_type != UserType.ADMIN or principal.agent is not None:
            raise ForbiddenException(ExceptionMessage.FORBIDDEN)

    def _squad_of_run_agent(self, principal: PrincipalDTO) -> str | None:
        """Refuse whoever may not work with runs, and return the squad of the agent, None without one."""
        if principal.user_type not in (UserType.ADMIN, UserType.ENGINEER):
            raise ForbiddenException(ExceptionMessage.FORBIDDEN)
        if principal.agent is None:
            return None
        squad = _AGENT_SQUAD.get(principal.agent)
        if squad is None:
            raise ForbiddenException(ExceptionMessage.FORBIDDEN)
        return squad

    def _owner(self, name: str) -> str:
        product = PRODUCTS.get(name)
        if product is None:
            raise UnprocessableEntityException(ExceptionMessage.PRODUCT_NOT_FOUND)
        return product.squad
