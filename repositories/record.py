from fastapi import Depends

from abstractions.abstraction import ILayer
from constants.model import Model
from dependencies.model import ModelDependency
from models.record import Record


class RecordRepository(ILayer):
    """Shared storage metadata for quotas and blocklist documents."""

    def __init__(self, *, model: type[Record] = Depends(ModelDependency(Model.RECORD))):
        self.model = model

    @property
    def fields(self):
        return self.model.model_fields

    @ILayer.step(__name__, "repository.record.create")
    def new_record(self, **fields):
        return self.model(**fields)
