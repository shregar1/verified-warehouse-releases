"""A FastAPI provider and a lazy class binding for non-HTTP consumers.

Import DTODependency from dependencies.dto. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    DTODependency: A FastAPI provider and a lazy class binding for non-HTTP consumers.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.dto import DTODependency
    >>> from inspect import signature
    >>> 'factory' in signature(DTODependency.resolve).parameters
    True
"""

from dataclasses import dataclass
from inspect import Signature

from abstractions.dependency import resolve_dependency
from dependencies.abstraction import IDependency
from factories.dto import DTOFactory


@dataclass(frozen=True)
class DTODependency(IDependency):
    """A FastAPI provider and a lazy class binding for non-HTTP consumers.

    Attributes:
        operation (str | type | None): Operation.

    Methods:
        resolve(factory) (Any): Resolve the requested DTO binding.

    Example:
        >>> from dependencies.dto import DTODependency
        >>> from inspect import signature
        >>> 'factory' in signature(DTODependency.resolve).parameters
        True
    """

    # Make the zero-argument provider explicit for FastAPI's descriptor inspection.
    __signature__ = Signature()
    operation: str | type | None

    @IDependency.step(__name__, "dto.resolve")
    def resolve(self, factory):
        """Resolve the requested DTO binding.

        Args:
            factory (Any): Factory used to construct the requested implementation.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        return factory.get_class(self.operation)

    def __call__(self):
        """Invoke DTODependency with the supplied arguments.

        Args:
            None.

        Returns:
            Any: Value produced by invoking DTODependency.

        Raises:
            None.
        """
        return resolve_dependency(self, DTOFactory)

    def __get__(self, instance, owner=None):
        """Resolve the descriptor for the current owner.

        Args:
            instance (Any): Instance.
            owner (Any): Principal or squad responsible for this resource.

        Returns:
            Any: Get result for DTODependency.

        Raises:
            None.
        """
        if instance is None:
            return self
        return self()
