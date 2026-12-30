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
        differs_from_reference(connection, product) (bool): Check for differences between the candidate and the independent reference query.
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

    # Per-query target, not a hard limit on a skewed key range.
    _RECONCILE_ROWS = 1_000_000

    def differs_from_reference(self, connection, product):
        """Compare exact row multiplicities in disjoint ranges of the leading grain key.

        Args:
            connection (Connection): Cursor holding the candidate and the materialized reference.
            product (Product): Contract whose grain determines the partition key.

        Returns:
            bool: True if any business row occurs a different number of times on the two sides.

        Raises:
            None.
        """
        key = '"' + product.grain[0].replace('"', '""') + '"'
        low, high, rows = connection.execute(
            f"SELECT min({key}), max({key}), count(*) FROM business_rows"
        ).fetchone()
        # Large line tables have numeric order IDs. Range filters let DuckDB skip
        # unrelated row groups. Other products and empty candidates need one pass.
        cuts = ()
        if rows > self._RECONCILE_ROWS and type(low) is int:
            batches = (rows + self._RECONCILE_ROWS - 1) // self._RECONCILE_ROWS
            width = (high - low) // batches + 1
            cuts = range(low + width, high + 1, width)

        lower = None
        for upper in (*cuts, None):
            # The reference can contain nulls or keys outside the candidate's
            # range. Leave both ends open and include nulls in the first pass.
            if lower is None and upper is None:
                predicate = "TRUE"
            elif lower is None:
                predicate = f"({key} IS NULL OR {key} < {upper})"
            elif upper is None:
                predicate = f"{key} >= {lower}"
            else:
                predicate = f"{key} >= {lower} AND {key} < {upper}"

            # Equal rows fall into the same range. Group the full business row,
            # including nullable fields, and cancel one occurrence at a time.
            difference = connection.execute(f"""
                SELECT * EXCLUDE (__alpha_delta)
                FROM (
                    SELECT 1 AS __alpha_delta, * FROM business_rows WHERE {predicate}
                    UNION ALL
                    SELECT -1 AS __alpha_delta, * FROM raw_reference WHERE {predicate}
                ) AS occurrences
                GROUP BY ALL
                HAVING sum(__alpha_delta) <> 0
                LIMIT 1
            """).fetchone()
            if difference is not None:
                return True
            lower = upper
        return False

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
