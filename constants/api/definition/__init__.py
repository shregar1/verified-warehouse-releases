from constants.api.definition.abstraction import IDefinitionAPIConstant
from constants.api.role import Role
from dtos.middleware import APIDTO, APIDefinitionDTO, AgentAccessDTO
from dtos.request.accounts import Credentials, NewUser
from dtos.request.refresh import Refresh
from dtos.response.envelope import Envelope
from dtos.response.payloads import PAYLOADS

NO_AGENT = AgentAccessDTO(action=None)


class APIDefinition(IDefinitionAPIConstant):
    CREATE = APIDTO(
        operation_id="create",
        path="/auth/users",
        method="POST",
        role=Role.OPERATOR,
        request_model=NewUser,
        response_model=Envelope[PAYLOADS["create"]],
        status_code=201,
        agent_access=NO_AGENT,
    )
    REMOVE = APIDTO(
        operation_id="remove",
        path="/auth/users/{username}",
        method="DELETE",
        role=Role.OPERATOR,
        request_model=None,
        response_model=Envelope[PAYLOADS["remove"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    LOGIN = APIDTO(
        operation_id="login",
        path="/auth/login",
        method="POST",
        role=Role.PUBLIC,
        request_model=Credentials,
        response_model=Envelope[PAYLOADS["login"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    LOGOUT = APIDTO(
        operation_id="logout",
        path="/auth/logout",
        method="POST",
        role=Role.READER,
        request_model=None,
        response_model=Envelope[PAYLOADS["logout"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    ME = APIDTO(
        operation_id="me",
        path="/auth/me",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=Envelope[PAYLOADS["me"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    HEALTH = APIDTO(
        operation_id="health",
        path="/health",
        method="GET",
        role=Role.PUBLIC,
        request_model=None,
        response_model=Envelope[PAYLOADS["health"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    RELEASE = APIDTO(
        operation_id="release",
        path="/release",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=Envelope[PAYLOADS["release"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    PRODUCTS = APIDTO(
        operation_id="products",
        path="/products",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=Envelope[PAYLOADS["products"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    PRODUCT = APIDTO(
        operation_id="product",
        path="/products/{name}",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=Envelope[PAYLOADS["product"]],
        status_code=200,
        agent_access=NO_AGENT,
    )
    REFRESH = APIDTO(
        operation_id="refresh",
        path="/refresh",
        method="POST",
        role=Role.OPERATOR,
        request_model=Refresh,
        response_model=Envelope[PAYLOADS["refresh"]],
        status_code=200,
        agent_access=NO_AGENT,
    )


APIS = APIDefinitionDTO(
    apis=tuple(v for v in vars(APIDefinition).values() if isinstance(v, APIDTO))
).apis
__all__ = ["APIDefinition", "APIS", "IDefinitionAPIConstant"]
