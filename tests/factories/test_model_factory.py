"""Test model factory behavior.

Run these cases with python -m unittest tests.factories.test_model_factory.

Class:
    ModelFactoryTests: Exercise model factory behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from constants.model import Model
from dependencies.repository import RepositoryDependency
from factories.abstraction import IFactory
from factories.model import ModelFactory
from factories.repository import RepositoryFactory
from models.product import Product
from tests.factories.abstraction import IFactoryTest


class ModelFactoryTests(IFactoryTest, TestCase):
    """Exercise model factory behavior.

    Attributes:
        None.

    Methods:
        test_incompatible_override_is_rejected() (None): Verify that incompatible override is rejected.
        test_factory_inheritance_and_injected_repository_models() (None): Verify that factory inheritance and injected repository models.

    Example:
        None.
    """

    def test_incompatible_override_is_rejected(self):
        """Verify that incompatible override is rejected.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(TypeError):
            ModelFactory({Model.IDENTITY: Product})

    def test_factory_inheritance_and_injected_repository_models(self):
        """Verify that factory inheritance and injected repository models.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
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
