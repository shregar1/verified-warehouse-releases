"""Manage persistence for product records.

Import ProductRepository, definitions, default_products from repositories.warehouse.product. Obtain the repository through its dependency provider.

Class:
    ProductRepository: Manage persistence for product records.

Method:
    definitions(model) (dict): Return definitions.
    default_products(model) (Any): Return default products.

Var:
    None.

Example:
    >>> from repositories.warehouse.product import ProductRepository
    >>> from inspect import signature
    >>> 'connection' in signature(ProductRepository.materialize).parameters
    True
"""

from functools import cache

from fastapi import Depends

from constants.model import Model
from constants.warehouse.definitions import DEFINITIONS
from dependencies.model import ModelDependency
from models.product import Product
from repositories.warehouse.abstraction import IWarehouseRepository


def definitions(model):
    """Return definitions.

    Args:
        model (type): Model type used to represent stored records.

    Returns:
        dict: Definitions result.

    Raises:
        None.
    """
    return {name: model(*args) for name, args in DEFINITIONS.items()}


@cache
def default_products(model):
    # Legacy callers edit this mapping in place to apply product contract changes.
    """Return default products.

    Args:
        model (type): Model type used to represent stored records.

    Returns:
        Any: Default products result.

    Raises:
        None.
    """
    return definitions(model)


class ProductRepository(IWarehouseRepository):
    """Manage persistence for product records.

    Attributes:
        model (type[Product]): Model type used to represent stored records.
        products (Any): Product names or definitions involved in the operation.

    Methods:
        materialize(connection, product, artifact, inputs) (None): Create the candidate table using the selected input artifacts.
        schemas(connection, product, artifact) (tuple): Compare the candidate columns with the declared reference schema.
        invalid_grain(connection, product, artifact) (bool): Detect null or duplicate keys at the declared product grain.
        differs_from_reference(connection) (bool): Check for differences between the candidate and the independent reference query.
        row_count(connection, artifact) (Any): Count the materialized rows for the verification record.

    Example:
        >>> from repositories.warehouse.product import ProductRepository
        >>> from inspect import signature
        >>> 'connection' in signature(ProductRepository.materialize).parameters
        True
    """

    @IWarehouseRepository.step(__name__, "repository.products.load")
    def __init__(
        self, *, model: type[Product] = Depends(ModelDependency(Model.PRODUCT))
    ):
        """Initialize ProductRepository with model.

        Args:
            model (type[Product]): Model type used to represent stored records.

        Returns:
            None.

        Raises:
            None.
        """
        self.model = model
        self.products = (
            default_products(model) if model is Product else definitions(model)
        )

    def materialize(self, connection, product, artifact, inputs):
        """Create the candidate table using the selected input artifacts.

        Args:
            connection (Connection): Open database connection for this unit of work.
            product (Any): Product to build, verify or read.
            artifact (str): Physical table holding a product version.
            inputs (Mapping): Inputs required by the operation.

        Returns:
            None.

        Raises:
            None.
        """
        from migrations.records import PRODUCT_FIELDS

        sql = product.sql.format_map(inputs)
        connection.execute(
            f"CREATE TABLE {artifact} AS SELECT *, {PRODUCT_FIELDS} FROM ({sql})"
        )

    def schemas(self, connection, product, artifact):
        """Compare the candidate columns with the declared reference schema.

        Args:
            connection (Connection): Open database connection for this unit of work.
            product (Any): Product to build, verify or read.
            artifact (str): Physical table holding a product version.

        Returns:
            tuple: Schemas result for ProductRepository.

        Raises:
            None.
        """
        from migrations.records import BUSINESS

        connection.execute(f"CREATE TEMP TABLE raw_reference AS {product.reference}")
        connection.execute(
            f"CREATE TEMP VIEW business_rows AS SELECT {BUSINESS} FROM {artifact}"
        )
        actual = connection.execute("DESCRIBE business_rows").fetchall()
        expected = connection.execute("DESCRIBE raw_reference").fetchall()
        return [row[:2] for row in actual], [row[:2] for row in expected]

    def invalid_grain(self, connection, product, artifact):
        """Detect null or duplicate keys at the declared product grain.

        Args:
            connection (Connection): Open database connection for this unit of work.
            product (Any): Product to build, verify or read.
            artifact (str): Physical table holding a product version.

        Returns:
            bool: Whether the invalid grain check succeeds.

        Raises:
            None.
        """
        grain = ", ".join(product.grain)
        has_null = " OR ".join(f"{column} IS NULL" for column in product.grain)
        return (
            connection.execute(f"""
            SELECT 1 FROM {artifact} GROUP BY {grain}
            HAVING count(*) > 1 OR {has_null} LIMIT 1
        """).fetchone()
            is not None
        )

    def differs_from_reference(self, connection):
        """Check for differences between the candidate and the independent reference query.

        Args:
            connection (Connection): Open database connection for this unit of work.

        Returns:
            bool: Whether the differs from reference check succeeds.

        Raises:
            None.
        """
        return (
            connection.execute("""
            (SELECT * FROM business_rows EXCEPT ALL SELECT * FROM raw_reference)
            UNION ALL
            (SELECT * FROM raw_reference EXCEPT ALL SELECT * FROM business_rows)
            LIMIT 1
        """).fetchone()
            is not None
        )

    def row_count(self, connection, artifact):
        """Count the materialized rows for the verification record.

        Args:
            connection (Connection): Open database connection for this unit of work.
            artifact (str): Physical table holding a product version.

        Returns:
            Any: Row count result for ProductRepository.

        Raises:
            None.
        """
        return connection.execute(f"SELECT count(*) FROM {artifact}").fetchone()[0]
