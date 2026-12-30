from typing import Literal

from pydantic import ConfigDict, Field

from constants.api.role import Role
from dtos.middleware.abstraction import IMiddlewareDTO
from dtos.middleware.agent import AgentAccessDTO
from dtos.request.abstraction import IRequestDTO
from dtos.response.envelope import Envelope


class APIDTO(IMiddlewareDTO):
    """The transport contract for one operation."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    operation_id: str = Field(min_length=1)
    path: str = Field(pattern=r"^/")
    method: Literal["GET", "POST", "DELETE"]
    role: Role
    request_model: type[IRequestDTO] | None = None
    response_model: type[Envelope]
    status_code: int = Field(default=200, ge=200, lt=300)
    agent_access: AgentAccessDTO

    @property
    def url(self) -> str:
        return self.path
