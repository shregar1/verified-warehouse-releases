"""Lattice Pi per-request controllers adapted for synchronous FastAPI endpoints."""

import inspect
from abc import abstractmethod
from typing import Any

from fastapi import APIRouter, Depends

from abstractions.abstraction import ILayer, reference_urn
from controllers.responses import success
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.orchestrator import OrchestratorDependency
from dependencies.utility import UtilityDependency
from dtos.request.abstraction import IRequestDTO
from exceptions.app import ApplicationError


class ControllerLayer(ILayer):
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        handle = vars(cls).get("handle")
        if handle is None:
            return
        if not hasattr(handle, "__api__"):
            raise ValueError(f"Missing API definition for {cls.__name__}")
        cls.definition, cls.dependencies = handle.__api__
        cls.path = cls.definition.url
        cls.name = cls.definition.operation_id
        cls.methods = (cls.definition.method,)
        cls.status_code = cls.definition.status_code
        cls.access_role = cls.definition.role

    def __init__(self, orchestrator):
        self.orchestrator = orchestrator

    @abstractmethod
    def handle(self, *args: Any, **kwargs: Any) -> Any:
        pass

    @classmethod
    def register(cls, router: APIRouter) -> None:
        # FastAPI resolves constructor dependencies per request. A synchronous
        # endpoint keeps DuckDB and password hashing off the event loop.
        def endpoint(*, _orchestrator, _response_dto, **kwargs):
            _controller = cls(_orchestrator)
            try:
                sanitize = UtilityDependency("sanitize").get()
                data = sanitize(_controller.handle(**kwargs), cls.name)
                return success(
                    cls.name, data, _controller.request_urn, reference_urn.get(), _response_dto
                )
            except ApplicationError as error:
                raise ExceptionDependency.resolve(error) from error

        signature = inspect.signature(cls.handle, eval_str=True)
        params = list(signature.parameters.values())[1:]
        bodies = [
            p.annotation
            for p in params
            if isinstance(p.annotation, type) and issubclass(p.annotation, IRequestDTO)
        ]
        expected = cls.definition.request_model
        if bodies != ([expected] if expected else []):
            raise ValueError(f"Request DTO mismatch for {cls.name}")
        provider = OrchestratorDependency(cls.name).provider()
        params.append(
            inspect.Parameter(
                "_orchestrator",
                inspect.Parameter.KEYWORD_ONLY,
                default=Depends(provider),
            )
        )
        params.append(
            inspect.Parameter(
                "_response_dto",
                inspect.Parameter.KEYWORD_ONLY,
                default=Depends(DTODependency(cls.name)),
            )
        )
        endpoint.__signature__ = signature.replace(parameters=params)
        error_model = DTODependency(None)()
        router.add_api_route(
            cls.path,
            endpoint,
            methods=list(cls.methods),
            status_code=cls.status_code,
            name=cls.name,
            response_model=cls.definition.response_model,
            dependencies=cls.dependencies,
            responses={
                code: {"model": error_model}
                for code in (400, 401, 403, 404, 408, 409, 413, 422, 429, 500, 503)
            },
        )
