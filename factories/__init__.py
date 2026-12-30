"""Expose the public interface of factories.

Import shared names from factories and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for factories.
    dto.py: Resolve registered types only. Values are always constructed by the consumer.
    exception.py: Create fresh exceptions for each failure.
    middleware.py: Select and construct middleware implementations.
    model.py: Select and construct model implementations.
    orchestrator.py: Select and construct orchestrator implementations.
    repository.py: Select and construct repository implementations.
    services.py: One set of admission limits and backend clients per application.
    utility.py: Load registered providers lazily so tracing can start before storage is imported.

Example:
    >>> from factories import IFactory
    >>> IFactory is not None
    True
"""

from importlib import import_module

from factories.abstraction import IFactory

# Import concrete providers only when requested, since each layer imports its parent.
_MODULES = {
    "DTOFactory": "dto",
    "ExceptionFactory": "exception",
    "MiddlewareFactory": "middleware",
    "ModelFactory": "model",
    "OrchestratorFactory": "orchestrator",
    "RepositoryFactory": "repository",
    "ServiceFactory": "services",
    "UtilityFactory": "utility",
}
__all__ = ["IFactory", *_MODULES]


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
