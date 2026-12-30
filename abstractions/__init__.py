"""Expose the public interface of abstractions.

Import shared names from abstractions and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: One inherited logging contract. Shared instances never store request state.
    configuration.py: Resolve application configuration and policy.
    constant.py: Define constant abstractions types.
    controller.py: Lattice Pi per-request controllers adapted for synchronous FastAPI endpoints.
    decorator.py: Apply controller policy metadata.
    dependency.py: Share resolved dependencies only within the active ASGI request.
    dto.py: Provide common behavior for the DTO layer.
    exception.py: Share tracing across application and HTTP exceptions.
    factory.py: Construct registered components using request-scoped dependencies.
    middleware.py: Process requests with the active context.
    migration.py: Shared context for migration implementations.
    model.py: Keep request context separate from persisted row fields.
    orchestrator.py: Provide common behavior for the orchestrator layer.
    repository.py: Access storage through the injected model.
    script.py: Shared context for script implementations.
    service.py: Execute a business operation with its injected collaborators.
    test.py: Shared context for test implementations.
    utility.py: Shared context for utility implementations.

Example:
    >>> from abstractions import ILayer
    >>> ILayer is not None
    True
"""

from importlib import import_module

from abstractions.abstraction import ILayer

_LAYERS = {
    "FactoryLayer": "abstractions.factory",
    "ServiceLayer": "abstractions.service",
    "ExceptionLayer": "abstractions.exception",
    "DependencyLayer": "abstractions.dependency",
    "DecoratorLayer": "abstractions.decorator",
    "ModelLayer": "abstractions.model",
    "RepositoryLayer": "abstractions.repository",
    "ConfigurationLayer": "abstractions.configuration",
    "MiddlewareLayer": "abstractions.middleware",
    "ConstantLayer": "abstractions.constant",
    "ControllerLayer": "abstractions.controller",
    "OrchestratorLayer": "abstractions.orchestrator",
    "DTOLayer": "abstractions.dto",
    "UtilityLayer": "abstractions.utility",
    "ScriptLayer": "abstractions.script",
    "MigrationLayer": "abstractions.migration",
    "TestLayer": "abstractions.test",
}

__all__ = ["ILayer", *_LAYERS]


def __getattr__(name):
    """Resolve a named attribute on demand.

    Args:
        name (Any): Name that identifies the requested item.

    Returns:
        Any: Getattr result.

    Raises:
        AttributeError: When name not in _LAYERS evaluates to true.
    """
    if name not in _LAYERS:
        raise AttributeError(name)
    return getattr(import_module(_LAYERS[name]), name)
