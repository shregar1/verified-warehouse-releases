"""Compatibility view of the default product repository.

Import PRODUCTS from constants.warehouse.product.

Class:
    None.

Method:
    None.

Var:
    PRODUCTS (Any): Named value for products.

Example:
    >>> from constants.warehouse.product import PRODUCTS
"""

from constants.model import Model
from dependencies.repository import RepositoryDependency

PRODUCTS = RepositoryDependency(Model.PRODUCT).resolve().products
