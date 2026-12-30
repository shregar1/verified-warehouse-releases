"""Define repository dependencies types.

Import RepositoryDependency, RepositoryBinding from dependencies.repository. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    RepositoryDependency: Resolve repository providers for dependency injection.
    RepositoryBinding: An application binding with a separate fallback for standalone callers.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.repository import RepositoryDependency
    >>> from inspect import signature
    >>> 'factory' in signature(RepositoryDependency.resolve).parameters
    True
"""

from dataclasses import dataclass
from functools import cached_property
from inspect import Parameter, Signature

from fastapi import Depends, Request

from abstractions.dependency import constructor_dependencies, in_request, resolve_dependency
from constants.model import Model
from dependencies.abstraction import IDependency
from factories.repository import RepositoryFactory


@dataclass(frozen=True)
class RepositoryDependency(IDependency):
    """Resolve repository providers for dependency injection.

    Attributes:
        key (Model | str): Lookup key for the requested entry.

    Methods:
        resolve(factory=None, **kwargs) (Any): Resolve the requested repository binding.

    Example:
        >>> from dependencies.repository import RepositoryDependency
        >>> from inspect import signature
        >>> 'factory' in signature(RepositoryDependency.resolve).parameters
        True
    """
    key: Model | str

    @property
    def __signature__(self):
        """Expose the parameters FastAPI should resolve for this provider.

        Args:
            None.

        Returns:
            Signature: Parameters exposed to the dependency resolver.

        Raises:
            None.
        """
        target = RepositoryFactory.registry[self.key]
        return Signature(
            [
                Parameter("request", Parameter.KEYWORD_ONLY, annotation=Request),
                *(
                    Parameter(name, Parameter.KEYWORD_ONLY, default=Depends(provider))
                    for name, provider in constructor_dependencies(target)
                ),
            ]
        )

    def __call__(self, request: Request, **resolved):
        """Invoke RepositoryDependency with the supplied arguments.

        Args:
            request (Request): Incoming request and its scoped state.
            resolved (dict): Resolved.

        Returns:
            Any: Value produced by invoking RepositoryDependency.

        Raises:
            None.
        """
        factory = getattr(request.app.state, "repository_factory", None)
        if self.key == Model.IDENTITY:
            resolved.update(path=request.app.state.services.accounts.path, initialize=False)
        return self.resolve(factory, **resolved)

    @IDependency.step(__name__, "repository.resolve")
    def resolve(self, factory: RepositoryFactory | None = None, **kwargs):
        """Resolve the requested repository binding.

        Args:
            factory (RepositoryFactory | None): Factory used to construct the requested implementation.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        return (factory or RepositoryFactory()).get_instance(self.key, **kwargs)


class RepositoryBinding(IDependency):
    """An application binding with a separate fallback for standalone callers.

    Attributes:
        dependency (RepositoryDependency): Provider to resolve in the current scope.
        factory (Any): Factory used to construct the requested implementation.
        kwargs (dict): Additional keyword arguments.
        standalone (Any): Standalone.

    Methods:
        get() (Any): Select the request-scoped repository or reuse the standalone binding.

    Example:
        >>> from dependencies.repository import RepositoryBinding
        >>> callable(RepositoryBinding.get)
        True
    """

    def __init__(self, key, factory, **kwargs):
        """Initialize RepositoryBinding with key, factory, kwargs.

        Args:
            key (Any): Lookup key for the requested entry.
            factory (Any): Factory used to construct the requested implementation.
            kwargs (dict): Additional keyword arguments.

        Returns:
            None.

        Raises:
            None.
        """
        self.dependency = RepositoryDependency(key)
        self.factory = factory
        self.kwargs = kwargs

    @cached_property
    def standalone(self):
        """Resolve a repository outside the HTTP request lifecycle.

        Args:
            None.

        Returns:
            Any: Standalone result for RepositoryBinding.

        Raises:
            None.
        """
        return self.dependency.resolve(self.factory, **self.kwargs)

    def get(self):
        """Select the request-scoped repository or reuse the standalone binding.

        Args:
            None.

        Returns:
            Any: Get result for RepositoryBinding.

        Raises:
            None.
        """
        if not in_request():
            return self.standalone
        return resolve_dependency(self.dependency, self.factory, **self.kwargs)
