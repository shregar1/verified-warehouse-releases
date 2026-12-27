from typing import Annotated
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI, Request

from application import create_app
from configurations.runtime import Settings
from constants.layer.orchestrator import Orchestrator
from constants.layer.service import Service
from constants.layer.utility import Utility
from controllers.abstraction import IController
from dependencies.orchestrator import OrchestratorDependency
from dependencies.service import ServiceDependency
from dependencies.utility import UtilityDependency
from orchestrator.api.v1.release_fetch import ReleaseFetchOrchestrator
from services.release_fetch import ReleaseFetchService
from utilities.cache.redis import RedisUtility
from utilities.security.blacklist import BlacklistUtility
from utilities.security.jwt import JWTUtility


@pytest.mark.asyncio
async def test_controller_constructor_resolves_nested_overrides_once_per_request_and_unwinds():
    app = FastAPI()
    events = []
    controllers = []
    release_dependency = Depends(OrchestratorDependency(Orchestrator.RELEASE_FETCH))

    async def request_name(request: Request):
        return request.headers["x-request-id"]

    async def scoped_service(name: Annotated[str, Depends(request_name)]):
        events.append(("opened", name))
        try:
            yield ReleaseFetchService()
        finally:
            events.append(("closed", name))

    class Probe(IController):
        path = "/probe"

        def __init__(self, release_fetch: ReleaseFetchOrchestrator = release_dependency):
            super().__init__()
            self.release_fetch = release_fetch
            controllers.append(self)

        async def handle(
            self,
            request: Request,
            service: Annotated[ReleaseFetchService, Depends(ServiceDependency(Service.RELEASE_FETCH))],
        ):
            name = request.headers["x-request-id"]
            assert self.release_fetch.service is service
            events.append(("handled", name))
            if name == "failure":
                raise RuntimeError("simulated handler failure")
            return {"name": name}

        @property
        def entity(self):
            return "Probe"

    router = APIRouter()
    Probe.register(router)
    app.include_router(router)
    # Override with a new equivalent key after registration, as a consuming app would.
    app.dependency_overrides[ServiceDependency(Service.RELEASE_FETCH)] = scoped_service
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        first = await client.get("/probe", headers={"x-request-id": "first"})
        assert first.json() == {"name": "first"}
        with pytest.raises(RuntimeError, match="simulated handler failure"):
            await client.get("/probe", headers={"x-request-id": "failure"})

    assert events == [
        (event, name) for name in ("first", "failure") for event in ("opened", "handled", "closed")
    ]
    first, second = controllers
    assert first is not second
    assert first.release_fetch is not second.release_fetch
    assert first.release_fetch.service is not second.release_fetch.service


@pytest.mark.asyncio
async def test_redis_dependency_is_shared_across_requests_and_closed_by_lifespan(tmp_path, monkeypatch):
    app = create_app(Settings(local_directory=tmp_path))
    token = app.state.jwt.create_access_token("user", user_type_code="ADMIN")
    close = AsyncMock(wraps=app.state.cache.close)
    monkeypatch.setattr(app.state.cache, "close", close)

    @app.get("/counter")
    async def counter(
        cache: Annotated[RedisUtility, Depends(UtilityDependency(Utility.REDIS))],
        jwt: Annotated[JWTUtility, Depends(UtilityDependency(Utility.JWT))],
        policy: Annotated[BlacklistUtility, Depends(UtilityDependency(Utility.BLACKLIST))],
    ):
        assert jwt is app.state.jwt
        assert policy is app.state.blacklist
        assert cache is app.state.cache
        return await cache.increment("counter")

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"authorization": f"Bearer {token}"},
        ) as client,
    ):
        assert (await client.get("/counter")).json() == 1
        assert (await client.get("/counter")).json() == 2
        close.assert_not_awaited()
    close.assert_awaited_once_with()
