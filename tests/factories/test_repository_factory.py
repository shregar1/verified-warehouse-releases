"""Test repository factory behavior.

Run these cases with python -m unittest tests.factories.test_repository_factory.

Class:
    RepositoryFactoryTests: Exercise repository factory behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from constants.model import Model
from factories.repository import RepositoryFactory
from models.record import Record
from repositories.record import RecordRepository
from tests.factories.abstraction import IFactoryTest


class RepositoryFactoryTests(IFactoryTest, TestCase):
    """Exercise repository factory behavior.

    Attributes:
        None.

    Methods:
        test_record_repository_receives_model_class() (None): Verify that record repository receives model class.

    Example:
        None.
    """

    def test_record_repository_receives_model_class(self):
        """Verify that record repository receives model class.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        repo = RepositoryFactory().get_instance(Model.RECORD)
        self.assertIsInstance(repo, RecordRepository)
        self.assertIs(repo.model, Record)
        self.assertIsInstance(repo.new_record(), Record)
