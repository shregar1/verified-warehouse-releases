from importlib import import_module
from types import MappingProxyType

from factories.abstraction import IFactory


class UtilityFactory(IFactory):
    """Load registered providers lazily so tracing can start before storage is imported."""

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
        module, name = cls.registry[key]
        return getattr(import_module(module), name)

    @classmethod
    @IFactory.step(__name__, "utility.get_provider")
    def get_provider(cls, key):
        return cls.provider(key)
