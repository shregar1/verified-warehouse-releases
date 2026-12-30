from unittest import TestCase

from constants.model import Model
from factories.repository import RepositoryFactory
from models.record import Record
from repositories.record import RecordRepository
from tests.factories.abstraction import IFactoryTest


class RepositoryFactoryTests(IFactoryTest, TestCase):
    def test_record_repository_receives_model_class(self):
        repo = RepositoryFactory().get_instance(Model.RECORD)
        self.assertIsInstance(repo, RecordRepository)
        self.assertIs(repo.model, Record)
        self.assertIsInstance(repo.new_record(), Record)
