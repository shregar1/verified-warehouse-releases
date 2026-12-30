from dataclasses import dataclass

from constants.model import Model
from dependencies.abstraction import IDependency
from factories.model import ModelFactory


@dataclass(frozen=True)
class ModelDependency(IDependency):
    key: Model

    @IDependency.step(__name__, "model.resolve")
    def resolve(self, factory: ModelFactory | None = None) -> type:
        return (factory or ModelFactory()).get_class(self.key)
