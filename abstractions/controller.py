"""Lattice Pi per-request controllers adapted for synchronous FastAPI endpoints.

Import ControllerLayer from abstractions.controller.

Class:
    ControllerLayer: Provide common behavior for the controller layer.

Method:
    None.

Var:
    None.

Example:
    >>> from controllers import IController
    >>> from abstractions.controller import ControllerLayer
    >>> issubclass(IController, ControllerLayer)
    True
"""

import inspect
from abc import abstractmethod
from typing import Any

from fastapi import APIRouter, Depends, params as fastapi_params

from abstractions.abstraction import ILayer, reference_urn
from controllers.responses import success
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.orchestrator import OrchestratorDependency
from dependencies.utility import UtilityDependency
from dtos.request.abstraction import IRequestDTO
from exceptions.app import ApplicationError


class ControllerLayer(ILayer):
    """Provide common behavior for the controller layer.

    Attributes:
        orchestrator (Any): Coordinator for the requested use case.

    Methods:
        handle(*args, **kwargs) (Any): Handle the controller layer request and return its response.
        register(router) (None): Expose the controller handler as a route with its constructor dependencies.

    Example:
        >>> from controllers import IController
        >>> from abstractions.controller import ControllerLayer
        >>> issubclass(IController, ControllerLayer)
        True
    """

    def __init_subclass__(cls, **kwargs):
        """Initialize the declarations of a newly defined subclass.

        Args:
            kwargs (dict): Additional keyword arguments.

        Returns:
            None.

        Raises:
            ValueError: Missing API definition for cls. name.
        """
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
        """Initialize ControllerLayer with orchestrator.

        Args:
            orchestrator (Any): Coordinator for the requested use case.

        Returns:
            None.

        Raises:
            None.
        """
        self.orchestrator = orchestrator

    @abstractmethod
    def handle(self, *args: Any, **kwargs: Any) -> Any:
        """Handle the controller layer request and return its response.

        Args:
            args (Any): Additional positional arguments.
            kwargs (Any): Additional keyword arguments.

        Returns:
            Any: Response for the controller layer endpoint.

        Raises:
            None.
        """
        pass

    @classmethod
    def register(cls, router: APIRouter) -> None:
        # FastAPI resolves constructor dependencies per request. A synchronous
        # endpoint keeps DuckDB and password hashing off the event loop.
        """Expose the controller handler as a route with its constructor dependencies.

        Args:
            router (APIRouter): Router that receives endpoint registrations.

        Returns:
            None.

        Raises:
            ValueError: Request DTO mismatch for cls.name.
        """
        def construct(**values):
            """Instantiate the controller from resolved constructor arguments.

            Args:
                values (dict): Values.

            Returns:
                Any: Construct result.

            Raises:
                None.
            """
            return cls(**values)

        constructor = inspect.signature(cls.__init__, eval_str=True)
        providers = []
        for parameter in list(constructor.parameters.values())[1:]:
            if parameter.name == "orchestrator" and parameter.default is inspect.Parameter.empty:
                parameter = parameter.replace(default=Depends(OrchestratorDependency(cls.name)))
            if isinstance(parameter.default, fastapi_params.Depends):
                providers.append(parameter.replace(kind=inspect.Parameter.KEYWORD_ONLY))
        construct.__signature__ = inspect.Signature(providers)

        def endpoint(*, _controller, _response_dto, **kwargs):
            """Invoke the resolved controller and adapt its result for FastAPI.

            Args:
                _controller (Any): Controller.
                _response_dto (Any): Response dto.
                kwargs (dict): Additional keyword arguments.

            Returns:
                Any: Endpoint result.

            Raises:
                None.
            """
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
        params.append(
            inspect.Parameter(
                "_controller",
                inspect.Parameter.KEYWORD_ONLY,
                default=Depends(construct),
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
