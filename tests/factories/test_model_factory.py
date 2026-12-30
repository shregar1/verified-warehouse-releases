from unittest import TestCase

from constants.model import Model
from dependencies.repository import RepositoryDependency
from factories.abstraction import IFactory
from factories.model import ModelFactory
from factories.repository import RepositoryFactory
from models.product import Product
from tests.factories.abstraction import IFactoryTest


class ModelFactoryTests(IFactoryTest, TestCase):
    def test_incompatible_override_is_rejected(self):
        with self.assertRaises(TypeError):
            ModelFactory({Model.IDENTITY: Product})

    def test_factory_inheritance_and_injected_repository_models(self):
        self.assertIn(IFactory, ModelFactory.__bases__)
        overrides = {
            key: type(f"Custom{model.__name__}", (model,), {})
            for key, model in ModelFactory.registry.items()
        }
        factory = RepositoryFactory(ModelFactory(overrides))
        for key in Model:
            with self.subTest(model=key):
                options = {"path": ":memory:", "initialize": False} if key == Model.IDENTITY else {}
                repository = RepositoryDependency(key).resolve(factory, **options)
                self.assertIs(repository.model, overrides[key])
