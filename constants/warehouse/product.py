"""Compatibility view of the default product repository."""

from constants.model import Model
from dependencies.repository import RepositoryDependency

PRODUCTS = RepositoryDependency(Model.PRODUCT).resolve().products
