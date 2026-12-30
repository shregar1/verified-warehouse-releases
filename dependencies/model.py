"""Resolve model providers for dependency injection.

Import ModelDependency from dependencies.model. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    ModelDependency: Resolve model providers for dependency injection.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.model import ModelDependency
    >>> from inspect import signature
    >>> 'factory' in signature(ModelDependency.resolve).parameters
    True
"""

from dataclasses import dataclass

from fastapi import Request

from constants.model import Model
from dependencies.abstraction import IDependency
from factories.model import ModelFactory


@dataclass(frozen=True)
class ModelDependency(IDependency):
    """Resolve model providers for dependency injection.

    Attributes:
        key (Model): Lookup key for the requested entry.

    Methods:
        resolve(factory=None) (type): Resolve the requested model binding.

    Example:
        >>> from dependencies.model import ModelDependency
        >>> from inspect import signature
        >>> 'factory' in signature(ModelDependency.resolve).parameters
        True
    """
    key: Model

    def __call__(self, request: Request) -> type:
        """Invoke ModelDependency with the supplied arguments.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            type: Value produced by invoking ModelDependency.

        Raises:
            None.
        """
        repositories = getattr(request.app.state, "repository_factory", None)
        return self.resolve(getattr(repositories, "models", None))

    @IDependency.step(__name__, "model.resolve")
    def resolve(self, factory: ModelFactory | None = None) -> type:
        """Resolve the requested model binding.

        Args:
            factory (ModelFactory | None): Factory used to construct the requested implementation.

        Returns:
            type: Value selected by the dependency provider.

        Raises:
            None.
        """
        return (factory or ModelFactory()).get_class(self.key)
