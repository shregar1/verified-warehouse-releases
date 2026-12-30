"""Select and construct repository implementations.

Import RepositoryFactory from factories.repository. Resolve registered implementations through the corresponding dependency.

Class:
    RepositoryFactory: Select and construct repository implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.repository import RepositoryFactory
    >>> from inspect import signature
    >>> 'key' in signature(RepositoryFactory.get_instance).parameters
    True
"""

from types import MappingProxyType

from abstractions.dependency import constructor_dependencies, resolve_dependency
from constants.model import Model
from factories.abstraction import IFactory
from factories.model import ModelFactory
from repositories.accounts import AccountRepository
from repositories.record import RecordRepository
from repositories.security import SecurityStores
from repositories.warehouse.catalog import CandidateRepository, ReleaseRepository
from repositories.warehouse.database import WarehouseDatabase
from repositories.warehouse.product import ProductRepository
from repositories.warehouse.reader import Reader


class RepositoryFactory(IFactory):
    """Select and construct repository implementations.

    Attributes:
        registry (MappingProxyType): Mapping from supported keys to their implementations.
        resources (MappingProxyType): Resources.
        models (ModelFactory | None): Model provider used by repository construction.

    Methods:
        get_instance(key, **kwargs) (Any): Construct the registered implementation with the resolved dependencies.

    Example:
        >>> from factories.repository import RepositoryFactory
        >>> from inspect import signature
        >>> 'key' in signature(RepositoryFactory.get_instance).parameters
        True
    """
    registry = MappingProxyType(
        {
            Model.IDENTITY: AccountRepository,
            Model.RECORD: RecordRepository,
            Model.PRODUCT: ProductRepository,
            Model.CANDIDATE: CandidateRepository,
            Model.RELEASE: ReleaseRepository,
        }
    )

    resources = MappingProxyType(
        {
            "database": WarehouseDatabase,
            "reader": Reader,
            "security": SecurityStores,
        }
    )

    def __init__(self, models: ModelFactory | None = None):
        """Initialize RepositoryFactory with models.

        Args:
            models (ModelFactory | None): Model provider used by repository construction.

        Returns:
            None.

        Raises:
            None.
        """
        self.models = models

    def get_instance(self, key: Model | str, **kwargs):
        """Construct the registered implementation with the resolved dependencies.

        Args:
            key (Model | str): Lookup key for the requested entry.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Any: New instance of the registered implementation.

        Raises:
            None.
        """
        with self.step(__name__, "repository.get_instance", model=key):
            repository = self.resources[key] if key in self.resources else self.registry[key]
            for name, dependency in constructor_dependencies(repository):
                if name not in kwargs:
                    kwargs[name] = resolve_dependency(dependency, self.models)
            return repository(**kwargs)
