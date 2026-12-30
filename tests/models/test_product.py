"""Test product behavior.

Run these cases with python -m unittest tests.models.test_product.

Class:
    ProductTests: Exercise product behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from dataclasses import replace
from unittest import TestCase

from models.product import Product
from tests.models.abstraction import IModelTest


class ProductTests(IModelTest, TestCase):
    """Exercise product behavior.

    Attributes:
        None.

    Methods:
        test_sql_change_invalidates_contract_while_owner_change_does_not() (None): Verify that sql change invalidates contract while owner change does not.

    Example:
        None.
    """

    def test_sql_change_invalidates_contract_while_owner_change_does_not(self):
        """Verify that sql change invalidates contract while owner change does not.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        product = Product("owner", (), ("month",), "sql", "ref")
        self.assertNotEqual(product.contract, replace(product, sql="changed").contract)
        self.assertEqual(product.contract, replace(product, owner="other").contract)
