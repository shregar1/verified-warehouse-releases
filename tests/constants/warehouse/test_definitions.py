from unittest import TestCase

from constants.warehouse.product import PRODUCTS
from tests.constants.warehouse.abstraction import IWarehouseConstantTest


class DefinitionsTests(IWarehouseConstantTest, TestCase):
    def test_dependencies_are_declared_and_grains_nonempty(self):
        for name, product in PRODUCTS.items():
            with self.subTest(product=name):
                self.assertTrue(product.grain)
                self.assertNotIn(name, product.dependencies)
                self.assertFalse(set(product.dependencies) - PRODUCTS.keys())
