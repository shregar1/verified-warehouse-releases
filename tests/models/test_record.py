"""Test record behavior.

Run these cases with python -m unittest tests.models.test_record.

Class:
    RecordTests: Exercise record behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from models.record import Record
from tests.models.abstraction import IModelTest


class RecordTests(IModelTest, TestCase):
    """Exercise record behavior.

    Attributes:
        None.

    Methods:
        test_metadata_and_urn_are_per_record() (None): Verify that metadata and urn are per record.

    Example:
        None.
    """

    def test_metadata_and_urn_are_per_record(self):
        """Verify that metadata and urn are per record.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        first, second = Record(), Record()
        first.metadata["source"] = "test"
        self.assertEqual(second.metadata, {})
        self.assertNotEqual(first.urn, second.urn)
        self.assertEqual(first.created_at, first.updated_at)
        self.assertIsNotNone(first.created_at.tzinfo)
