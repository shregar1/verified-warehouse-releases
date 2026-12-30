"""Load registered providers lazily so tracing can start before storage is imported.

Import UtilityFactory from factories.utility. Resolve registered implementations through the corresponding dependency.

Class:
    UtilityFactory: Load registered providers lazily so tracing can start before storage is imported.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.utility import UtilityFactory
    >>> from inspect import signature
    >>> 'key' in signature(UtilityFactory.provider).parameters
    True
"""

from importlib import import_module
from types import MappingProxyType

from factories.abstraction import IFactory


class UtilityFactory(IFactory):
    """Load registered providers lazily so tracing can start before storage is imported.

    Attributes:
        registry (MappingProxyType): Mapping from supported keys to their implementations.

    Methods:
        provider(key) (Any): Select the registered utility provider for a key.
        get_provider(key) (Any): Get provider.

    Example:
        >>> from factories.utility import UtilityFactory
        >>> from inspect import signature
        >>> 'key' in signature(UtilityFactory.provider).parameters
        True
    """

    registry = MappingProxyType(
        {
            "budget": ("utilities.budget", "Budget"),
            "principal_budget": ("utilities.budget", "PrincipalBudget"),
            "device_hmac": ("utilities.hmac", "DeviceHMAC"),
            "dependency_levels": ("utilities.warehouse.plan", "dependency_levels"),
            "log_identity": ("utilities.log_identity", "log_identity"),
            "private_log": ("utilities.operational_logs", "private_log"),
            "request_filter": ("utilities.tracing", "RequestFilter"),
            "sanitize": ("utilities.privacy", "sanitize"),
            "stage": ("utilities.tracing", "stage"),
        }
    )

    @classmethod
    def provider(cls, key):
        """Select the registered utility provider for a key.

        Args:
            key (Any): Lookup key for the requested entry.

        Returns:
            Any: Provider result for UtilityFactory.

        Raises:
            None.
        """
        module, name = cls.registry[key]
        return getattr(import_module(module), name)

    @classmethod
    @IFactory.step(__name__, "utility.get_provider")
    def get_provider(cls, key):
        """Get provider.

        Args:
            key (Any): Lookup key for the requested entry.

        Returns:
            Any: Provider returned to the caller.

        Raises:
            None.
        """
        return cls.provider(key)
