"""Represent agent access data exchanged between layers.

Import AgentAccessDTO from dtos.middleware.agent.

Class:
    AgentAccessDTO: Represent agent access data exchanged between layers.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.middleware.agent import AgentAccessDTO
    >>> from inspect import signature
    >>> 'agent' in signature(AgentAccessDTO.allows).parameters
    True
"""

from typing import Literal

from pydantic import ConfigDict

from dtos.middleware.abstraction import IMiddlewareDTO
from dtos.middleware.access import AccessDTO


class AgentAccessDTO(IMiddlewareDTO):
    """Represent agent access data exchanged between layers.

    Attributes:
        model_config (ConfigDict): Pydantic settings applied when validating and serializing this model.
        action (Literal['read', 'write', 'delete'] | None): Action.
        blocked (frozenset[str]): Blocked.

    Methods:
        allows(agent, grants) (bool): Return allows for AgentAccessDTO.

    Example:
        >>> from dtos.middleware.agent import AgentAccessDTO
        >>> from inspect import signature
        >>> 'agent' in signature(AgentAccessDTO.allows).parameters
        True
    """
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: Literal["read", "write", "delete"] | None
    blocked: frozenset[str] = frozenset()

    def allows(self, agent: str, grants: AccessDTO) -> bool:
        """Return allows for AgentAccessDTO.

        Args:
            agent (str): Agent.
            grants (AccessDTO): Grants.

        Returns:
            bool: Whether the allows check succeeds.

        Raises:
            None.
        """
        return bool(
            agent
            and self.action
            and agent not in self.blocked
            and grants.can(self.action)
        )
