"""Run one MCP worker against a configured API and identity provider."""

from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from constants.mcp import MCPSetting
from dtos.mcp.setting import MCPSettingDTO
from mcp_server.backend import ExternalLoginBackend
from mcp_server.server import MCPServer
from utilities.env import EnvUtility


def from_environment() -> MCPServer:
    env = EnvUtility()
    setting = MCPSettingDTO.build(
        agent=env.require(MCPSetting.AGENT),
        agent_key=env.require(MCPSetting.AGENT_KEY),
        mcp_key=env.require(MCPSetting.MCP_KEY),
        public_url=env.require(MCPSetting.PUBLIC_URL),
        backend_url=env.require(MCPSetting.BACKEND_URL),
        host=env.get(MCPSetting.HOST),
        port=env.get_int(MCPSetting.PORT),
    )
    login = env.get("MCP_LOGIN_URL")
    path = env.get("MCP_LOGIN_PATH")
    if bool(login) == bool(path):
        raise ValueError("Set exactly one of MCP_LOGIN_URL or MCP_LOGIN_PATH")
    if path and (not path.startswith("/") or path.startswith("//")):
        raise ValueError("MCP_LOGIN_PATH must be a path on the backend")
    if login and login.startswith("/"):
        raise ValueError("MCP_LOGIN_URL must include its origin")
    return MCPServer(setting, ExternalLoginBackend(setting, login or path))


def main() -> None:
    load_dotenv(Path.cwd() / ".env")
    server = from_environment()
    uvicorn.run(
        server.build(),
        host=server.setting.host,
        port=server.setting.port,
        proxy_headers=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
