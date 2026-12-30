from unittest import TestCase

from constants.model import Model
from factories.model import ModelFactory
from models.product import Product


class ModelFactoryTests(TestCase):
    def test_incompatible_override_is_rejected(self):
        with self.assertRaises(TypeError):
            ModelFactory({Model.IDENTITY: Product})
