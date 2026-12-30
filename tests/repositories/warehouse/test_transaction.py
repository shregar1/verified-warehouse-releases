from unittest import TestCase
from unittest.mock import Mock, call

from repositories.warehouse.database import transaction
from tests.repositories.warehouse.abstraction import IWarehouseRepositoryTest


class TransactionTests(IWarehouseRepositoryTest, TestCase):
    def test_commit_or_rollback(self):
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
