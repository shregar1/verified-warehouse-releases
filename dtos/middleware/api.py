"""Describe the HTTP contract and access policy of one operation.

Import APIDTO from dtos.middleware.api.

Class:
    APIDTO: Describe the HTTP contract and access policy of one operation.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.middleware.api import APIDTO
    >>> 'operation_id' in APIDTO.model_fields
    True
"""

from typing import Literal

from pydantic import ConfigDict, Field

from constants.api.role import Role
from dtos.middleware.abstraction import IMiddlewareDTO
from dtos.middleware.agent import AgentAccessDTO
from dtos.request.abstraction import IRequestDTO
from dtos.response.envelope import Envelope


class APIDTO(IMiddlewareDTO):
    """Describe the HTTP contract and access policy of one operation.

    Attributes:
        model_config (ConfigDict): Pydantic settings applied when validating and serializing this model.
        operation_id (str): Unique name of the API operation.
        path (str): Location of the target resource.
        method (Literal['GET', 'POST', 'DELETE']): HTTP verb for the operation.
        role (Role): Access level assigned to the principal.
        request_model (type[IRequestDTO] | None): Schema used to validate the incoming payload.
        response_model (type[Envelope]): Schema used to serialize a successful response.
        status_code (int): HTTP status sent to the caller.
        agent_access (AgentAccessDTO): Policy controlling agent access to the operation.
        url (str): Destination or resource address.

    Methods:
        None.

    Example:
        >>> from dtos.middleware.api import APIDTO
        >>> 'operation_id' in APIDTO.model_fields
        True
    """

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
        """Return the route URL defined by this operation.

        Args:
            None.

        Returns:
            str: Path returned to the caller.

        Raises:
            None.
        """
        return self.path
