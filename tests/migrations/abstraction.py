"""Define the common interface for tests.migrations.

Use this module when assembling fixtures and test helpers for migrations.

Class:
    IMigrationTest: Define the shared migration test contract.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from tests.abstraction import ITest


class IMigrationTest(ITest):
    """Define the shared migration test contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        None.
    """
