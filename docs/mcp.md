# Use the warehouse through MCP

An MCP worker signs a person in and gives an AI agent the warehouse operations that both the agent and the person may use. Run one worker for each agent: the four squad builders, `SHARED_MODELS_BUILDER`, `SALES_BUILDER`, `FULFILLMENT_BUILDER` and `REPORTING_BUILDER`, and `ANALYST`. The other warehouse agents run only inside the coordinator and cannot have a key. Every call goes to the API with the person's token and the agent's keys, and the API checks both.

The tools are named after the API operations, such as `release_fetch` for `GET /api/v1/release/fetch`, which returns the active release. Builders may also get `product_list`, `product_fetch`, `run_create`, `run_fetch` and `run_list`. The analyst gets only the read tools of products and releases. No agent can force a rebuild or start maintenance.

## Configure the API

Run `warehouse-agent-key` once for the MCP server key and once for each agent, in a private terminal. Keep the raw keys in the secret stores of the workers. The API and the workers read the same hashes and permissions from `auth/agent/config.json` in `WAREHOUSE_CONFIG_DIR`, for example `/etc/warehouse/auth/agent/config.json`, readable by the service users.

```json
{
  "mcp_key_hash": "<server key hash>",
  "agents": {
    "SALES_BUILDER": {
      "key_hash": "<agent key hash>",
      "access": {"read": true, "write": true, "delete": false},
      "tags": ["PRODUCT", "RELEASE", "RUN"]
    },
    "ANALYST": {
      "key_hash": "<agent key hash>",
      "access": {"read": true, "write": false, "delete": false},
      "tags": ["PRODUCT", "RELEASE"]
    }
  }
}
```

A tool needs the matching tag and access flag: `run_create` writes, the others read. If `MONGO_URL` is set, configuration is read from MongoDB. Use `python -m scripts.import_configs` to import the external directory into the selected database. Restart the coordinator and the workers after changing credentials or permissions.

## Connect an identity service

The operator supplies the login endpoint. Each worker posts JSON with `email`, `password` and `agent` to it. Service keys and API bearer tokens stay out of that request. The identity service verifies the credentials and authorizes the requested agent. A successful HTTP 200 response contains a JSON grant like this one.

```json
{
  "status": "SUCCESS",
  "data": {
    "access_token": "<short-lived API token>",
    "user_urn": "<person>",
    "user_type": "ENGINEER",
    "expires_at": 1900000000
  }
}
```

Use the actual expiry in Unix seconds. The API token must pass the API's JWT checks and carry the same `sub` as `user_urn`, `user_type_code` equal to `user_type` (`ADMIN`, `ENGINEER` or `ANALYST`), `agent` equal to the requested agent, and `squads`, the list of squads the person belongs to (`SHARED_MODELS`, `SALES`, `FULFILLMENT`, `REPORTING`). Through a builder agent a person works only on the products of its squad, and must be an administrator or belong to that squad. Login refusals may use HTTP 401 or 403. Keep passwords, tokens and sign-in query strings out of access logs.

## Deploy as a service

The release bundle carries a second locked requirement set for the workers, `requirements-mcp.txt`, covered by the same manifest digest as the API's. Each agent has its own unit, release root and environment file. On the worker host:

1. Create the unprivileged `warehouse-mcp` user and `/srv/warehouse-mcp`, writable by the release operator and read-only to the service user. Install [warehouse-mcp@.service](../deploy/warehouse-mcp@.service) under `/etc/systemd/system`, reload systemd and enable `warehouse-mcp@<AGENT>.service` for each agent. The operator needs permission to restart and reset only these units.
2. Write `/etc/warehouse/mcp-<AGENT>.env`, readable only by root and the release operator, with the settings below. Set exactly one unquoted line `WAREHOUSE_STAGE=staging` or `WAREHOUSE_STAGE=production`, and exactly one line `MCP_AGENT=<AGENT>`. Give every worker on the host its own `MCP_PORT`.

   ```dotenv
   WAREHOUSE_STAGE=staging
   WAREHOUSE_CONFIG_DIR=/etc/warehouse
   MCP_AGENT=ANALYST
   MCP_AGENT_KEY=<raw agent key>
   MCP_KEY=<raw server key>
   MCP_PUBLIC_URL=https://mcp-analyst.example.org
   MCP_BACKEND_URL=https://warehouse.example.org
   MCP_LOGIN_URL=https://identity.example.org/sign-in
   MCP_PORT=8100
   ```

   For a login endpoint on the API host, replace `MCP_LOGIN_URL` with `MCP_LOGIN_PATH=/sign-in`. HTTP is allowed only on loopback, and redirects are rejected.
3. Deploy with `python3 deploy/release.py mcp /path/to/bundle --digest DIGEST --stage staging --agent ANALYST`, or choose `mcp-staging` or `mcp-production` and the agent in the [release workflow](../.github/workflows/release.yml) with self-hosted runners labeled `warehouse-mcp-staging` and `warehouse-mcp-production`. It verifies the bundle, installs it with hash-checked dependencies under `/srv/warehouse-mcp/<AGENT>`, switches that agent's `current` link, restarts its unit and waits up to a minute for `GET /health` on `MCP_HOST` and `MCP_PORT`.
4. A failed restart or health check restores the previous installation. To go back later, run `python3 deploy/release.py rollback-mcp --stage staging --agent ANALYST` on the host.

The health check confirms the worker is listening. It does not identify the running bundle, so confirm `/srv/warehouse-mcp/<AGENT>/current` after a deployment. Deploy the API first when a release changes an operation.

## Run and verify

To run a worker by hand, set the settings above and run `python -m mcp_server`. The default bind address is `127.0.0.1` on port `8100`. Forward the public host through the TLS proxy and connect the MCP client to `https://mcp-analyst.example.org/mcp`. After sign-in, list tools and call `release_fetch`. Verify that a builder cannot run another squad's products.

The command runs a single worker with in-memory pending codes. For multiple workers, construct `MCPServer(setting, ExternalLoginBackend(setting, login_url), code_redis=client).build()` with shared settings and an async Redis client supporting `GETDEL`. The caller closes the Redis client.
