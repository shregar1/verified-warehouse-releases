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
    if name not in _MODULES:
        raise AttributeError(name)
    value = getattr(import_module(f"{__name__}.{_MODULES[name]}"), name)
    globals()[name] = value
    return value
