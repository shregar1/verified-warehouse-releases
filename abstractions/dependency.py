"""Share resolved dependencies only within the active ASGI request."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from inspect import signature
from threading import RLock

from fastapi import params

from abstractions.abstraction import ILayer


class DependencyLayer(ILayer):
    """Resolve dependencies within the active request scope."""


class RequestDependencies(DependencyLayer):
    def __init__(self, overrides):
        self.overrides = overrides
        self.values = {}
        # An executor can run multiple copies of this context concurrently.
        self.lock = RLock()

    def resolve(self, dependency, factory, kwargs):
        key = (dependency, factory, tuple(sorted(kwargs.items())))
        with self.lock:
            if key not in self.values:
                override = self.overrides.get(dependency)
                self.values[key] = override() if override is not None else dependency.resolve(factory, **kwargs)
            return self.values[key]


_current = ContextVar("request_dependencies", default=None)


@contextmanager
def dependency_scope(scope):
    dependencies = RequestDependencies(scope["app"].dependency_overrides)
    token = _current.set(dependencies)
    try:
        yield
    finally:
        _current.reset(token)


def resolve_dependency(dependency, factory, **kwargs):
    current = _current.get()
    if current is None:
        return dependency.resolve(factory, **kwargs)
    return current.resolve(dependency, factory, kwargs)


@cache
def constructor_dependencies(target):
    # Cache only the declarations. Model classes may differ per request.
    return tuple(
        (name, parameter.default.dependency)
        for name, parameter in signature(target.__init__).parameters.items()
        if isinstance(parameter.default, params.Depends)
    )


def in_request():
    return _current.get() is not None
