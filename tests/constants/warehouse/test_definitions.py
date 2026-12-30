"""Test definitions behavior.

Run these cases with python -m unittest tests.constants.warehouse.test_definitions.

Class:
    DefinitionsTests: Exercise definitions behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from constants.warehouse.product import PRODUCTS
from tests.constants.warehouse.abstraction import IWarehouseConstantTest


class DefinitionsTests(IWarehouseConstantTest, TestCase):
    """Exercise definitions behavior.

    Attributes:
        None.

    Methods:
        test_dependencies_are_declared_and_grains_nonempty() (None): Verify that dependencies are declared and grains nonempty.

    Example:
        None.
    """

    def test_dependencies_are_declared_and_grains_nonempty(self):
        """Verify that dependencies are declared and grains nonempty.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for name, product in PRODUCTS.items():
            with self.subTest(product=name):
                self.assertTrue(product.grain)
                self.assertNotIn(name, product.dependencies)
                self.assertFalse(set(product.dependencies) - PRODUCTS.keys())
