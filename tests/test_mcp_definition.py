from constants.api.agent_action import AgentAction
from constants.api.definition import APIDefinition
from constants.api.path import APIPath
from constants.mcp_definition import MCPDefinition
from dtos.mcp import MCPDTO
from mcp_server.tools import ToolCatalog


def test_mcp_definitions_preserve_api_metadata():
    # No operation served yet has a value in its path, so a copy of the release read stands in.
    by_path = APIDefinition.RELEASE_FETCH.model_copy(update={"path": APIPath.RUN_FETCH})
    for api in (APIDefinition.RELEASE_FETCH, by_path):
        definition = MCPDefinition.from_api(api)
        assert isinstance(definition, MCPDTO)
        tool = ToolCatalog._tool(definition)
        assert tool.name == api.operation_id
        assert tool.title == api.summary
        assert tool.description == api.description.text(api.user_types)
        assert tool.annotations.read_only_hint == (api.agent_access.action == AgentAction.READ)
        assert tool.annotations.destructive_hint == (api.agent_access.action == AgentAction.DELETE)
        for name in MCPDefinition.PATH_VALUE.findall(api.url):
            assert name in tool.input_schema["properties"]
            assert name in tool.input_schema["required"]
