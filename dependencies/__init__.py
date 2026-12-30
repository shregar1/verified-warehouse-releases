"""Expose the public interface of dependencies.

Import shared names from dependencies and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dependencies.
    dto.py: A FastAPI provider and a lazy class binding for non-HTTP consumers.
    exception.py: Resolve exception providers for dependency injection.
    middleware.py: Resolve middleware providers for dependency injection.
    model.py: Resolve model providers for dependency injection.
    orchestrator.py: Resolve orchestrator providers for dependency injection.
    repository.py: Define repository dependencies types.
    services.py: Resolve service providers for dependency injection.
    utility.py: Resolve utility providers for dependency injection.

Example:
    >>> from dependencies import IDependency
    >>> IDependency is not None
    True
"""

from importlib import import_module

from dependencies.abstraction import IDependency

# Import concrete providers only when requested, since each layer imports its parent.
_MODULES = {
    "DTODependency": "dto",
    "ExceptionDependency": "exception",
    "MiddlewareDependency": "middleware",
    "ModelDependency": "model",
    "OrchestratorDependency": "orchestrator",
    "RepositoryBinding": "repository",
    "RepositoryDependency": "repository",
    "ServiceDependency": "services",
    "UtilityDependency": "utility",
}
__all__ = ["IDependency", *_MODULES]


def __getattr__(name):
    """Resolve a named attribute on demand.

    Args:
        name (Any): Name that identifies the requested item.

    Returns:
        Any: Value returned to the caller.

    Raises:
        AttributeError: When name not in _MODULES evaluates to true.
    """
    if name not in _MODULES:
        raise AttributeError(name)
    value = getattr(import_module(f"{__name__}.{_MODULES[name]}"), name)
    globals()[name] = value
    return value
