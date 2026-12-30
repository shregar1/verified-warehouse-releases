from types import MappingProxyType

from abstractions.dependency import constructor_dependencies, resolve_dependency
from constants.model import Model
from factories.abstraction import IFactory
from factories.model import ModelFactory
from repositories.accounts import AccountRepository
from repositories.record import RecordRepository
from repositories.warehouse.catalog import CandidateRepository, ReleaseRepository
from repositories.warehouse.product import ProductRepository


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

    def __init__(self, models: ModelFactory | None = None):
        self.models = models

    def get_instance(self, key: Model, **kwargs):
        with self.step(__name__, "repository.get_instance", model=key):
            repository = self.registry[key]
            for name, dependency in constructor_dependencies(repository):
                if name not in kwargs:
                    kwargs[name] = resolve_dependency(dependency, self.models)
            return repository(**kwargs)
