"""Resolve utility providers for dependency injection.

Import UtilityDependency, identity_masker from dependencies.utility. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    UtilityDependency: Resolve utility providers for dependency injection.

Method:
    identity_masker() (Any): Resolve the logging identity masker without tracing its own lookup.

Var:
    None.

Example:
    >>> from dependencies.utility import UtilityDependency
    >>> from inspect import signature
    >>> 'factory' in signature(UtilityDependency.resolve).parameters
    True
"""

from dataclasses import dataclass
from functools import cache

from abstractions.dependency import resolve_dependency
from dependencies.abstraction import IDependency
from factories.utility import UtilityFactory


@dataclass(frozen=True)
class UtilityDependency(IDependency):
    """Resolve utility providers for dependency injection.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        resolve(factory) (Any): Resolve the requested utility binding.
        get() (Any): Resolve the utility provider for the configured key.

    Example:
        >>> from dependencies.utility import UtilityDependency
        >>> from inspect import signature
        >>> 'factory' in signature(UtilityDependency.resolve).parameters
        True
    """
    key: str

    @IDependency.step(__name__, "utility.resolve")
    def resolve(self, factory):
        """Resolve the requested utility binding.

        Args:
            factory (Any): Factory used to construct the requested implementation.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        return factory.get_provider(self.key)

    def get(self):
        """Resolve the utility provider for the configured key.

        Args:
            None.

        Returns:
            Any: Get result for UtilityDependency.

        Raises:
            None.
        """
        return resolve_dependency(self, UtilityFactory)

    def __call__(self, *args, **kwargs):
        """Invoke UtilityDependency with the supplied arguments.

        Args:
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Any: Value produced by invoking UtilityDependency.

        Raises:
            None.
        """
        return self.get()(*args, **kwargs)


@cache
def identity_masker():
    # This provider creates log fields for dependency resolution itself.
    # Tracing its own lookup would recursively start another log record.
    """Resolve the logging identity masker without tracing its own lookup.

    Args:
        None.

    Returns:
        Any: Identity masker result.

    Raises:
        None.
    """
    return UtilityFactory.provider("log_identity")
