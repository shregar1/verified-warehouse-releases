from dataclasses import dataclass

from abstractions.abstraction import ILayer
from constants.model import Model
from factories.repository import RepositoryFactory


@dataclass(frozen=True)
class RepositoryDependency(ILayer):
    key: Model

    @ILayer.step(__name__, "repository.resolve")
    def resolve(self, factory: RepositoryFactory | None = None, **kwargs):
        return (factory or RepositoryFactory()).get_instance(self.key, **kwargs)
