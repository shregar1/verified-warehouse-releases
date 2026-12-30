from abstractions.abstraction import ILayer
from models.record import Record


class RecordRepository(ILayer):
    """Shared storage metadata for quotas and blocklist documents."""

    def __init__(self, *, model: type[Record]):
        self.model = model

    @property
    def fields(self):
        return self.model.model_fields

    @ILayer.step(__name__, "repository.record.create")
    def new_record(self, **fields):
        return self.model(**fields)
