from constants.api.definition.abstraction import IDefinitionAPIConstant
from constants.api.role import Role
from dependencies.dto import DTODependency
from dtos.middleware import APIDTO, APIDefinitionDTO, AgentAccessDTO
from dtos.request.accounts import Credentials, NewUser
from dtos.request.refresh import Refresh

NO_AGENT = DTODependency(AgentAccessDTO)()(action=None)
_operation = DTODependency(APIDTO)()
_definitions = DTODependency(APIDefinitionDTO)()


class APIDefinition(IDefinitionAPIConstant):
    CREATE = _operation(
        operation_id="create",
        path="/auth/users",
        method="POST",
        role=Role.OPERATOR,
        request_model=DTODependency(NewUser)(),
        response_model=DTODependency("create")(),
        status_code=201,
        agent_access=NO_AGENT,
    )
    REMOVE = _operation(
        operation_id="remove",
        path="/auth/users/{username}",
        method="DELETE",
        role=Role.OPERATOR,
        request_model=None,
        response_model=DTODependency("remove")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    LOGIN = _operation(
        operation_id="login",
        path="/auth/login",
        method="POST",
        role=Role.PUBLIC,
        request_model=DTODependency(Credentials)(),
        response_model=DTODependency("login")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    LOGOUT = _operation(
        operation_id="logout",
        path="/auth/logout",
        method="POST",
        role=Role.READER,
        request_model=None,
        response_model=DTODependency("logout")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    ME = _operation(
        operation_id="me",
        path="/auth/me",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=DTODependency("me")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    HEALTH = _operation(
        operation_id="health",
        path="/health",
        method="GET",
        role=Role.PUBLIC,
        request_model=None,
        response_model=DTODependency("health")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    RELEASE = _operation(
        operation_id="release",
        path="/release",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=DTODependency("release")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    PRODUCTS = _operation(
        operation_id="products",
        path="/products",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=DTODependency("products")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    PRODUCT = _operation(
        operation_id="product",
        path="/products/{name}",
        method="GET",
        role=Role.READER,
        request_model=None,
        response_model=DTODependency("product")(),
        status_code=200,
        agent_access=NO_AGENT,
    )
    REFRESH = _operation(
        operation_id="refresh",
        path="/refresh",
        method="POST",
        role=Role.OPERATOR,
        request_model=DTODependency(Refresh)(),
        response_model=DTODependency("refresh")(),
        status_code=200,
        agent_access=NO_AGENT,
    )


APIS = _definitions(apis=tuple(v for v in vars(APIDefinition).values() if isinstance(v, APIDTO))).apis
__all__ = ["APIDefinition", "APIS", "IDefinitionAPIConstant"]
