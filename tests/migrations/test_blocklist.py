"""Test blocklist behavior.

Run these cases with python -m unittest tests.migrations.test_blocklist.

Class:
    BlocklistTests: Exercise blocklist behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock

from migrations.blocklist import VALIDATOR, migrate
from tests.migrations.abstraction import IMigrationTest


class BlocklistTests(IMigrationTest, TestCase):
    """Exercise blocklist behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_backfill_preserves_existing_fields_and_guards_every_write() (None): Verify that backfill preserves existing fields and guards every write.
        test_competing_update_stops_before_enforcing_schema() (None): Verify that competing update stops before enforcing schema.
        test_existing_validator_is_preserved() (None): Verify that existing validator is preserved.

    Example:
        None.
    """

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.db = MagicMock()
        self.collection = self.db["blacklist"]
        self.collection.options.return_value = {}
        self.collection.find.return_value = [{"_id": 1, "created_at": datetime(2025, 1, 1)}]

    def test_backfill_preserves_existing_fields_and_guards_every_write(self):
        """Verify that backfill preserves existing fields and guards every write.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        migrate(self.db)
        self.db.create_collection.assert_called_once_with("blacklist", validator=VALIDATOR)
        query, update = self.collection.update_one.call_args.args
        self.assertEqual(query.pop("_id"), 1)
        self.assertEqual(set(update["$set"]), {"updated_at", "is_deleted", "metadata", "urn"})
        self.assertEqual(query, {key: {"$exists": False} for key in update["$set"]})
        self.collection.create_index.assert_called_once_with("urn", unique=True)
        self.db.command.assert_called_once_with("collMod", "blacklist", validator=VALIDATOR)

    def test_competing_update_stops_before_enforcing_schema(self):
        """Verify that competing update stops before enforcing schema.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.db.list_collection_names.return_value = ["blacklist"]
        self.collection.update_one.return_value.matched_count = 0
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            migrate(self.db)
        self.db.create_collection.assert_not_called()
        self.collection.create_index.assert_not_called()
        self.db.command.assert_not_called()

    def test_existing_validator_is_preserved(self):
        """Verify that existing validator is preserved.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.collection.options.return_value = {"validator": {"different": True}}
        with self.assertRaisesRegex(ValueError, "manual reconciliation"):
            migrate(self.db)
        self.collection.find.assert_not_called()
        self.db.command.assert_not_called()
