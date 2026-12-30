"""Resolve service providers for dependency injection.

Import ServiceDependency, accounts, releases from dependencies.services. Use the provider in a dependency declaration to allow request-level overrides.

Class:
    ServiceDependency: Resolve service providers for dependency injection.

Method:
    None.

Var:
    accounts (ServiceDependency): Injected service dependency.
    releases (ServiceDependency): Injected service dependency.
    credentials (ServiceDependency): Authentication material for the account.
    security (ServiceDependency): Injected service dependency.

Example:
    >>> from dependencies.services import ServiceDependency
    >>> from inspect import signature
    >>> 'factory' in signature(ServiceDependency.resolve).parameters
    True
"""

from dataclasses import dataclass

from fastapi import Request

from dependencies.abstraction import IDependency
from factories.services import ServiceFactory


@dataclass(frozen=True)
class ServiceDependency(IDependency):
    """Resolve service providers for dependency injection.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        resolve(factory) (Any): Resolve the requested service binding.

    Example:
        >>> from dependencies.services import ServiceDependency
        >>> from inspect import signature
        >>> 'factory' in signature(ServiceDependency.resolve).parameters
        True
    """
    key: str

    @IDependency.step(__name__, "service.resolve")
    def resolve(self, factory: ServiceFactory):
        """Resolve the requested service binding.

        Args:
            factory (ServiceFactory): Factory used to construct the requested implementation.

        Returns:
            Any: Value selected by the dependency provider.

        Raises:
            None.
        """
        return factory.get_instance(self.key)

    def __call__(self, request: Request):
        """Invoke ServiceDependency with the supplied arguments.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            Any: Value produced by invoking ServiceDependency.

        Raises:
            None.
        """
        return self.resolve(request.app.state.services)


accounts = ServiceDependency("accounts")
releases = ServiceDependency("releases")
credentials = ServiceDependency("credentials")
security = ServiceDependency("security")
