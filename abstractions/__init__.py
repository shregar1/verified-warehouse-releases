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
    if name not in _LAYERS:
        raise AttributeError(name)
    return getattr(import_module(_LAYERS[name]), name)
