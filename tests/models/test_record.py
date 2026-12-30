from unittest import TestCase

from models.record import Record
from tests.models.abstraction import IModelTest


class RecordTests(IModelTest, TestCase):
    def test_metadata_and_urn_are_per_record(self):
        first, second = Record(), Record()
        first.metadata["source"] = "test"
        self.assertEqual(second.metadata, {})
        self.assertNotEqual(first.urn, second.urn)
        self.assertEqual(first.created_at, first.updated_at)
        self.assertIsNotNone(first.created_at.tzinfo)
