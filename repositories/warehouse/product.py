from functools import cache

from fastapi import Depends

from abstractions.abstraction import ILayer
from constants.model import Model
from constants.warehouse.definitions import DEFINITIONS
from dependencies.model import ModelDependency
from models.product import Product


def definitions(model):
    return {name: model(*args) for name, args in DEFINITIONS.items()}


@cache
def default_products(model):
    # Legacy callers edit this mapping in place to apply product contract changes.
    return definitions(model)


class ProductRepository(ILayer):
    @ILayer.step(__name__, "repository.products.load")
    def __init__(self, *, model: type[Product] = Depends(ModelDependency(Model.PRODUCT))):
        self.model = model
        self.products = default_products(model) if model is Product else definitions(model)
