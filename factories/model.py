from types import MappingProxyType

from constants.model import Model
from factories.abstraction import IFactory
from models.identity import Identity
from models.product import Product
from models.record import Record
from models.release import Candidate, Release


class ModelFactory(IFactory):
    registry = MappingProxyType(
        {
            Model.IDENTITY: Identity,
            Model.RECORD: Record,
            Model.PRODUCT: Product,
            Model.CANDIDATE: Candidate,
            Model.RELEASE: Release,
        }
    )

    def __init__(self, overrides=None):
        self._classes = dict(self.registry)
        for key, model in (overrides or {}).items():
            if not issubclass(model, self.registry[key]):
                raise TypeError(f"Incompatible model for {key}")
            self._classes[key] = model

    def get_class(self, key: Model) -> type:
        with self.step(__name__, "model.get_class", model=key):
            return self._classes[key]
