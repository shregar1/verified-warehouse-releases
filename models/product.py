from dataclasses import dataclass
from hashlib import sha256

from models.abstraction import IModel


@dataclass(frozen=True)
class Product(IModel):
    owner: str
    dependencies: tuple[str, ...]
    grain: tuple[str, ...]
    sql: str
    reference: str

    @property
    def contract(self):
        # Derived from the definition, so an edited product can never reuse evidence recorded for the old one.
        definition = repr((self.dependencies, self.grain, self.sql, self.reference))
        return int(sha256(definition.encode()).hexdigest()[:7], 16)  # 28 bits fit the INTEGER column
