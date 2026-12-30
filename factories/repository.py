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
        self.models = models

    def get_instance(self, key: Model | str, **kwargs):
        with self.step(__name__, "repository.get_instance", model=key):
            repository = self.resources[key] if key in self.resources else self.registry[key]
            for name, dependency in constructor_dependencies(repository):
                if name not in kwargs:
                    kwargs[name] = resolve_dependency(dependency, self.models)
            return repository(**kwargs)
