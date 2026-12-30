from types import MappingProxyType

from abstractions.abstraction import ILayer
from constants.model import Model
from dependencies.model import ModelDependency
from factories.model import ModelFactory
from repositories.accounts import AccountRepository
from repositories.record import RecordRepository
from repositories.warehouse.catalog import CandidateRepository, ReleaseRepository
from repositories.warehouse.product import ProductRepository


class RepositoryFactory(ILayer):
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
        self.models = models or ModelFactory()

    @ILayer.step(__name__, "repository.get_instance")
    def get_instance(self, key: Model, **kwargs):
        repository = self.registry[key]
        model = ModelDependency(key).resolve(self.models)
        return repository(model=model, **kwargs)
