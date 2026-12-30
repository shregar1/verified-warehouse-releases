"""Resolve middleware providers for dependency injection.

Import MiddlewareDependency from dependencies.middleware. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    MiddlewareDependency: Resolve middleware providers for dependency injection.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.middleware import MiddlewareDependency
    >>> from inspect import signature
    >>> 'factory' in signature(MiddlewareDependency.resolve).parameters
    True
"""

from dataclasses import dataclass

from dependencies.abstraction import IDependency


@dataclass(frozen=True)
class MiddlewareDependency(IDependency):
    """Resolve middleware providers for dependency injection.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        resolve(factory=None) (Any): Resolve the requested middleware binding.

    Example:
        >>> from dependencies.middleware import MiddlewareDependency
        >>> from inspect import signature
        >>> 'factory' in signature(MiddlewareDependency.resolve).parameters
        True
    """
    key: str

    @IDependency.step(__name__, "middleware.resolve")
    def resolve(self, factory=None):
        """Resolve the requested middleware binding.

        Args:
            factory (Any): Factory used to construct the requested implementation.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        if factory is None:
            from factories.middleware import MiddlewareFactory

            factory = MiddlewareFactory
        return factory.get_class(self.key)
