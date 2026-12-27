import json
from collections.abc import Mapping
from hashlib import sha256
from typing import Any

from dtos.warehouse.product import ProductDTO
from utilities.warehouse.abstraction import IWarehouseUtility


def _as_dict(value: Any) -> dict[Any, Any]:
    # A manifest is a read-only mapping, which json does not know.
    if isinstance(value, Mapping):
        return dict(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


class DigestUtility(IWarehouseUtility):
    """Canonical JSON, and SHA-256 digests of it."""

    def canonical_json(self, value: Any) -> str:
        """JSON with sorted keys and no spaces, so that equal values give equal text."""
        return json.dumps(value, sort_keys=True, separators=(",", ":"), default=_as_dict)

    def digest(self, value: Any) -> str:
        """The SHA-256 of the canonical JSON of value, as 64 hexadecimal digits."""
        return sha256(self.canonical_json(value).encode()).hexdigest()

    def contract(self, product: ProductDTO) -> str:
        """The digest of a product definition: its dependencies, grain, query and reference query.

        Evidence counts only for the digest it was recorded with, so a change to any of the four parts
        rebuilds the product. Which squad owns it is not part of the definition.
        """
        return self.digest(
            {
                "dependencies": product.dependencies,
                "grain": product.grain,
                "sql": product.sql,
                "reference": product.reference,
            }
        )
