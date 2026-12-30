"""Test transaction behavior.

Run these cases with python -m unittest tests.repositories.warehouse.test_transaction.

Class:
    TransactionTests: Exercise transaction behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock, call

from repositories.warehouse.database import transaction
from tests.repositories.warehouse.abstraction import IWarehouseRepositoryTest


class TransactionTests(IWarehouseRepositoryTest, TestCase):
    """Exercise transaction behavior.

    Attributes:
        None.

    Methods:
        test_commit_or_rollback() (None): Verify that commit or rollback.

    Example:
        None.
    """

    def test_commit_or_rollback(self):
        """Verify that commit or rollback.

        Args:
            None.

        Returns:
            None.

        Raises:
            ValueError: An input value is invalid.
        """
        db = Mock()
        with transaction(db):
            db.execute("work")
        self.assertEqual(
            db.execute.call_args_list, [call("BEGIN"), call("work"), call("COMMIT")]
        )
        db.reset_mock()
        with self.assertRaises(ValueError), transaction(db):
            raise ValueError
        self.assertEqual(db.execute.call_args_list, [call("BEGIN"), call("ROLLBACK")])
