from typing import Literal

from pydantic import ConfigDict

from dtos.middleware.abstraction import IMiddlewareDTO
from dtos.middleware.access import AccessDTO


class AgentAccessDTO(IMiddlewareDTO):
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: Literal["read", "write", "delete"] | None
    blocked: frozenset[str] = frozenset()

    def allows(self, agent: str, grants: AccessDTO) -> bool:
        return bool(
            agent
            and self.action
            and agent not in self.blocked
            and grants.can(self.action)
        )
