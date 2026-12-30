"""Lattice Pi per-request controllers adapted for synchronous FastAPI endpoints."""

import inspect
from abc import abstractmethod
from typing import Any

from fastapi import APIRouter, Depends

from abstractions.abstraction import ILayer, reference_urn
from controllers.responses import success
from dependencies.orchestrator import OrchestratorDependency
from dtos.response.envelope import Envelope
from dtos.response.payloads import PAYLOADS
from exceptions.app import ApplicationError
from exceptions.http import ControllerError
from utilities.privacy import sanitize


class ControllerLayer(ILayer):
    path: str
    name: str
    methods = ("GET",)
    status_code = 200

    def __init__(self, orchestrator):
        self.orchestrator = orchestrator

    @abstractmethod
    def handle(self, *args: Any, **kwargs: Any) -> Any:
        pass

    @classmethod
    def register(cls, router: APIRouter) -> None:
        # FastAPI resolves constructor dependencies per request. A synchronous
        # endpoint keeps DuckDB and password hashing off the event loop.
        def endpoint(*, _orchestrator, **kwargs):
            _controller = cls(_orchestrator)
            with _controller.step(__name__, f"controller.{cls.name}"):
                try:
                    data = sanitize(_controller.handle(**kwargs), cls.name)
                    return success(cls.name, data, _controller.urn, reference_urn.get())
                except ApplicationError as error:
                    raise ControllerError(error) from error

        signature = inspect.signature(cls.handle, eval_str=True)
        params = list(signature.parameters.values())[1:]
        provider = OrchestratorDependency(cls.name).provider()
        params.append(inspect.Parameter("_orchestrator", inspect.Parameter.KEYWORD_ONLY, default=Depends(provider)))
        endpoint.__signature__ = signature.replace(parameters=params)
        router.add_api_route(
            cls.path,
            endpoint,
            methods=list(cls.methods),
            status_code=cls.status_code,
            name=cls.name,
            response_model=Envelope[PAYLOADS[cls.name]],
            responses={
                code: {"model": Envelope[dict]}
                for code in (400, 401, 403, 404, 408, 409, 413, 422, 429, 500, 503)
            },
        )
