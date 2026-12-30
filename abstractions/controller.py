"""Lattice Pi per-request controllers adapted for synchronous FastAPI endpoints."""

import inspect
from abc import ABC, abstractmethod
from typing import Any

from fastapi import APIRouter, Depends


class ControllerLayer(ABC):
    path: str
    name: str
    methods = ("GET",)
    status_code = 200

    @abstractmethod
    def handle(self, *args: Any, **kwargs: Any) -> Any:
        pass

    @classmethod
    def register(cls, router: APIRouter) -> None:
        # FastAPI resolves constructor dependencies per request. A synchronous
        # endpoint keeps DuckDB and password hashing off the event loop.
        def endpoint(*, _controller, **kwargs):
            return _controller.handle(**kwargs)

        signature = inspect.signature(cls.handle, eval_str=True)
        params = list(signature.parameters.values())[1:]
        params.append(inspect.Parameter("_controller", inspect.Parameter.KEYWORD_ONLY, default=Depends(cls)))
        endpoint.__signature__ = signature.replace(parameters=params)
        router.add_api_route(
            cls.path, endpoint, methods=list(cls.methods), status_code=cls.status_code, name=cls.name
        )
