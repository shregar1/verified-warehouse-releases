from dataclasses import dataclass

from abstractions.abstraction import ILayer
from constants.model import Model
from factories.model import ModelFactory


@dataclass(frozen=True)
class ModelDependency(ILayer):
    key: Model

    @ILayer.step(__name__, "model.resolve")
    def resolve(self, factory: ModelFactory | None = None) -> type:
        return (factory or ModelFactory()).get_class(self.key)
