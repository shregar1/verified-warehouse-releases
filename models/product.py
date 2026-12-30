"""Represent the stored fields of a product record.

Import Product from models.product.

Class:
    Product: Represent the stored fields of a product record.

Method:
    None.

Var:
    None.

Example:
    >>> from models.product import Product
    >>> Product.__name__
    'Product'
"""

from dataclasses import dataclass
from hashlib import sha256

from models.abstraction import IModel


@dataclass(frozen=True)
class Product(IModel):
    """Represent the stored fields of a product record.

    Attributes:
        owner (str): Principal or squad responsible for this resource.
        dependencies (tuple[str, ...]): Inputs required before this operation can run.
        grain (tuple[str, ...]): Columns that uniquely identify an output row.
        sql (str): Sql.
        reference (str): Reference.
        contract (int): Contract.

    Methods:
        None.

    Example:
        >>> from models.product import Product
        >>> Product.__name__
        'Product'
    """
    owner: str
    dependencies: tuple[str, ...]
    grain: tuple[str, ...]
    sql: str
    reference: str

    @property
    def contract(self):
        # Derived from the definition, so an edited product can never reuse evidence recorded for the old one.
        """Identify the version of the product definition used for verification.

        Args:
            None.

        Returns:
            int: Contract result for Product.

        Raises:
            None.
        """
        definition = repr((self.dependencies, self.grain, self.sql, self.reference))
        return int(sha256(definition.encode()).hexdigest()[:7], 16)  # 28 bits fit the INTEGER column
