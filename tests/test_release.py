import asyncio
import secrets
import threading
from importlib.util import find_spec, module_from_spec
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from fastapi.testclient import TestClient

from application import create_app
from configurations.runtime import Settings
from constants.api.definition import APIDefinition
from constants.layer.agent import Agent
from dtos.configuration.auth.agent import AgentConfigurationDTO
from utilities.security.jwt import JWTUtility
from utilities.security.key import KeyUtility
from utilities.storage.s3 import S3StorageUtility


def auth(app, subject="owner", role="ADMIN", **claims):
    token = app.state.jwt.create_access_token(subject, user_type_code=role, **claims)
    return {"Authorization": f"Bearer {token}"}


def test_rotate_signing_keys():
    old = JWTUtility("a" * 40, "b" * 40)
    both = JWTUtility(
        "c" * 40, "d" * 40, previous_secret=old.secret, previous_refresh_secret=old.refresh_secret
    )
    current = JWTUtility(both.secret, both.refresh_secret)
    assert both.decode_access_token(old.create_access_token("alice"))["sub"] == "alice"
    assert both.decode_refresh_token(old.create_refresh_token("alice"))["sub"] == "alice"
    assert current.decode_access_token(both.create_access_token("alice"))["sub"] == "alice"
    with pytest.raises(jwt.InvalidTokenError):
        current.decode_access_token(old.create_access_token("alice"))
    with pytest.raises(jwt.InvalidTokenError):
        both.decode_access_token(old.create_refresh_token("alice"))
    with pytest.raises(ValueError, match="separate"):
        Settings(
            environment="production",
            jwt_secret="a" * 40,
            refresh_secret="b" * 40,
            previous_secret="b" * 40,
        )


@pytest.mark.asyncio
async def test_s3_probe_single_flight_after_timeouts():
    started = threading.Event()
    finish = threading.Event()

    def slow(**_):
        started.set()
        finish.wait(5)

    store = S3StorageUtility(bucket="test")
    store._client = Mock()
    store._client.head_bucket.side_effect = slow
    requests = [asyncio.create_task(store.ready()) for _ in range(4)]
    try:
        assert await asyncio.to_thread(started.wait, 2)
        for task in requests:
            task.cancel()
        await asyncio.gather(*requests, return_exceptions=True)
        probe = asyncio.create_task(store.ready())
        await asyncio.sleep(0)
        assert store._client.head_bucket.call_count == 1
    finally:
        finish.set()
    assert await probe
    assert store._client.head_bucket.call_count == 1
    assert await store.ready()
    assert store._client.head_bucket.call_count == 2
    await store.close()


WAREHOUSE_COUNTERS = (
    "runs_started",
    "runs_published",
    "runs_unchanged",
    "runs_failed",
    "run_conflicts",
    "contract_failures",
    "stale_publications",
    "tables_pruned",
    "backups",
    "maintenance_failures",
    "integrity_failures",
    "read_rejections",
    "fence_failures",
)


def test_metrics_are_private_and_aggregate(tmp_path):
    token = secrets.token_urlsafe(40)
    app = create_app(Settings(local_directory=tmp_path, metrics_token=token))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/metrics").status_code == 401
        assert client.get("/metrics", headers=auth(app)).status_code == 401
        result = client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
        assert result.status_code == 200 and token not in result.text
        assert 'warehouse_http_request_duration_seconds_bucket{le="+Inf"}' in result.text
        assert "warehouse_http_2xx_total" in result.text
        for name in WAREHOUSE_COUNTERS:
            assert f"\nwarehouse_{name}_total " in result.text, name


def test_warehouse_counters_start_at_zero():
    # A second copy of the module: the counters of this process may already have counted.
    spec = find_spec("utilities.metrics")
    fresh = module_from_spec(spec)
    spec.loader.exec_module(fresh)
    # A counter is exposed before anything counts it, so a rate starts at zero.
    assert {name: fresh._COUNTERS.get(name) for name in WAREHOUSE_COUNTERS} == dict.fromkeys(
        WAREHOUSE_COUNTERS, 0
    )
    assert not [name for name in fresh._COUNTERS if name.startswith(("upload_", "scanner_"))]


def agent_app(tmp_path, agent_key, mcp_key, *, read=True, tags=("RELEASE",)):
    """The application with one configured agent: the analyst."""
    keys = KeyUtility()
    config = AgentConfigurationDTO.model_validate(
        {
            "mcp_key_hash": keys.hash(mcp_key),
            "agents": {
                Agent.ANALYST: {
                    "key_hash": keys.hash(agent_key),
                    "access": {"read": read, "write": True, "delete": True},
                    "tags": list(tags),
                }
            },
        }
    )
    return create_app(
        Settings(local_directory=tmp_path),
        agent_configuration=SimpleNamespace(config=config),
        open_warehouse=False,
    )


def test_agent_reads_need_the_agents_keys_and_the_token_marked_for_it(tmp_path):
    keys = KeyUtility()
    agent_key, mcp_key = keys.generate(), keys.generate()
    app = agent_app(tmp_path, agent_key, mcp_key)
    url = APIDefinition.RELEASE_FETCH.url
    headers = {"x-agent": Agent.ANALYST, "x-agent-key": agent_key, "x-mcp-key": mcp_key}
    with TestClient(app) as client:
        person = auth(app, role="ANALYST")
        marked = auth(app, role="ANALYST", agent=Agent.ANALYST)
        # A permitted caller is answered 503: no warehouse is open.
        assert client.get(url, headers=person).status_code == 503
        assert client.get(url, headers={**marked, **headers}).status_code == 503
        # A marked token is nothing without the keys, or with a wrong one.
        assert client.get(url, headers=marked).status_code == 403
        for name in ("x-agent-key", "x-mcp-key"):
            wrong = {**marked, **headers, name: keys.generate()}
            assert client.get(url, headers=wrong).status_code == 403
        # A person's own token does not become the agent's by adding the keys.
        assert client.get(url, headers={**person, **headers}).status_code == 403


@pytest.mark.parametrize(
    "grant", [{"read": False}, {"tags": ("PRODUCT",)}], ids=["no-read-access", "other-area"]
)
def test_agent_reads_need_its_grant(tmp_path, grant):
    keys = KeyUtility()
    agent_key, mcp_key = keys.generate(), keys.generate()
    app = agent_app(tmp_path, agent_key, mcp_key, **grant)
    with TestClient(app) as client:
        headers = {
            **auth(app, role="ANALYST", agent=Agent.ANALYST),
            "x-agent": Agent.ANALYST,
            "x-agent-key": agent_key,
            "x-mcp-key": mcp_key,
        }
        response = client.get(APIDefinition.RELEASE_FETCH.url, headers=headers)
    assert response.status_code == 403, response.text
