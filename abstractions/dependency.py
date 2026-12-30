"""Share resolved dependencies only within the active ASGI request.

Import DependencyLayer, RequestDependencies, dependency_scope from abstractions.dependency.

Class:
    DependencyLayer: Resolve dependencies within the active request scope.
    RequestDependencies: Define request dependencies behavior for DependencyLayer.

Method:
    dependency_scope(scope) (Iterator): Install a scoped provider cache and restore the previous scope on exit.
    resolve_dependency(dependency, factory, **kwargs) (Any): Look up a provider override and reuse its value within the current scope.
    constructor_dependencies(target) (tuple): Collect the dependency providers declared on constructor parameters.
    in_request() (bool): Check whether a request scope is active.

Var:
    None.

Example:
    >>> from abstractions.dependency import DependencyLayer
    >>> DependencyLayer.__name__
    'DependencyLayer'
"""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from inspect import signature
from threading import RLock

from fastapi import params

from abstractions.abstraction import ILayer


class DependencyLayer(ILayer):
    """Resolve dependencies within the active request scope.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.dependency import DependencyLayer
        >>> DependencyLayer.__name__
        'DependencyLayer'
    """


class RequestDependencies(DependencyLayer):
    """Define request dependencies behavior for DependencyLayer.

    Attributes:
        overrides (Mapping): Explicit replacements for the default providers.
        values (dict): Values.
        lock (RLock): Lock.

    Methods:
        resolve(dependency, factory, kwargs) (Any): Resolve the requested request dependencies binding.

    Example:
        >>> from abstractions.dependency import RequestDependencies
        >>> from inspect import signature
        >>> 'dependency' in signature(RequestDependencies.resolve).parameters
        True
    """

    def __init__(self, overrides):
        """Initialize RequestDependencies with overrides.

        Args:
            overrides (Mapping): Explicit replacements for the default providers.

        Returns:
            None.

        Raises:
            None.
        """
        self.overrides = overrides
        self.values = {}
        # An executor can run multiple copies of this context concurrently.
        self.lock = RLock()

    def resolve(self, dependency, factory, kwargs):
        """Resolve the requested request dependencies binding.

        Args:
            dependency (Any): Provider to resolve in the current scope.
            factory (Any): Factory used to construct the requested implementation.
            kwargs (Any): Additional keyword arguments.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        key = (dependency, factory, tuple(sorted(kwargs.items())))
        with self.lock:
            if key not in self.values:
                override = self.overrides.get(dependency)
                self.values[key] = override() if override is not None else dependency.resolve(factory, **kwargs)
            return self.values[key]


_current = ContextVar("request_dependencies", default=None)


@contextmanager
def dependency_scope(scope):
    """Install a scoped provider cache and restore the previous scope on exit.

    Args:
        scope (Any): Context shared for this operation.

    Returns:
        Iterator: Values yielded during dependency scope.

    Raises:
        None.
    """
    dependencies = RequestDependencies(scope["app"].dependency_overrides)
    token = _current.set(dependencies)
    try:
        yield
    finally:
        _current.reset(token)


def resolve_dependency(dependency, factory, **kwargs):
    """Look up a provider override and reuse its value within the current scope.

    Args:
        dependency (Any): Provider to resolve in the current scope.
        factory (Any): Factory used to construct the requested implementation.
        kwargs (dict): Additional keyword arguments.

    Returns:
        Any: Resolve dependency result.

    Raises:
        None.
    """
    current = _current.get()
    if current is None:
        return dependency.resolve(factory, **kwargs)
    return current.resolve(dependency, factory, kwargs)


@cache
def constructor_dependencies(target):
    # Cache only the declarations. Model classes may differ per request.
    """Collect the dependency providers declared on constructor parameters.

    Args:
        target (Any): Target.

    Returns:
        tuple: Constructor dependencies result.

    Raises:
        None.
    """
    return tuple(
        (name, parameter.default.dependency)
        for name, parameter in signature(target.__init__).parameters.items()
        if isinstance(parameter.default, params.Depends)
    )


def in_request():
    """Check whether a request scope is active.

    Args:
        None.

    Returns:
        bool: Whether the in request check succeeds.

    Raises:
        None.
    """
    return _current.get() is not None
