from fastapi import Depends

from constants.model import Model
from dependencies.model import ModelDependency
from models.record import Record
from repositories.abstraction import IRepository


class RecordRepository(IRepository):
    """Shared storage metadata for quotas and blocklist documents."""

    def __init__(self, *, model: type[Record] = Depends(ModelDependency(Model.RECORD))):
        self.model = model

    @property
    def fields(self):
        return self.model.model_fields

    @IRepository.step(__name__, "repository.record.create")
    def new_record(self, **fields):
        return self.model(**fields)
