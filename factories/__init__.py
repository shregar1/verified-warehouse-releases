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
    if name not in _MODULES:
        raise AttributeError(name)
    value = getattr(import_module(f"{__name__}.{_MODULES[name]}"), name)
    globals()[name] = value
    return value
