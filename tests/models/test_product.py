from dataclasses import replace
from unittest import TestCase

from models.product import Product
from tests.models.abstraction import IModelTest


class ProductTests(IModelTest, TestCase):
    def test_sql_change_invalidates_contract_while_owner_change_does_not(self):
        product = Product("owner", (), ("month",), "sql", "ref")
        self.assertNotEqual(product.contract, replace(product, sql="changed").contract)
        self.assertEqual(product.contract, replace(product, owner="other").contract)
