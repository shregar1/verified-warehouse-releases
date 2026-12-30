"""Compatibility imports for product definitions."""

from constants.warehouse.product import PRODUCTS
from models.product import Product
from utilities.warehouse.plan import dependency_levels

__all__ = ["Product", "PRODUCTS", "dependency_levels"]
