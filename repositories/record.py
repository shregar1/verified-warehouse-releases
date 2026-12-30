"""Shared storage metadata for quotas and blocklist documents.

Import RecordRepository from repositories.record. Obtain the repository through its dependency provider.

Class:
    RecordRepository: Shared storage metadata for quotas and blocklist documents.

Method:
    None.

Var:
    None.

Example:
    >>> from repositories.record import RecordRepository
    >>> from inspect import signature
    >>> 'fields' in signature(RecordRepository.new_record).parameters
    True
"""

from fastapi import Depends

from constants.model import Model
from dependencies.model import ModelDependency
from models.record import Record
from repositories.abstraction import IRepository


class RecordRepository(IRepository):
    """Shared storage metadata for quotas and blocklist documents.

    Attributes:
        model (type[Record]): Model type used to represent stored records.
        fields (Any): Fields.

    Methods:
        new_record(**fields) (Any): Return new record for RecordRepository.

    Example:
        >>> from repositories.record import RecordRepository
        >>> from inspect import signature
        >>> 'fields' in signature(RecordRepository.new_record).parameters
        True
    """

    def __init__(self, *, model: type[Record] = Depends(ModelDependency(Model.RECORD))):
        """Initialize RecordRepository with model.

        Args:
            model (type[Record]): Model type used to represent stored records.

        Returns:
            None.

        Raises:
            None.
        """
        self.model = model

    @property
    def fields(self):
        """Return fields for RecordRepository.

        Args:
            None.

        Returns:
            Any: Model model fields returned to the caller.

        Raises:
            None.
        """
        return self.model.model_fields

    @IRepository.step(__name__, "repository.record.create")
    def new_record(self, **fields):
        """Return new record for RecordRepository.

        Args:
            fields (dict): Fields.

        Returns:
            Any: New record result for RecordRepository.

        Raises:
            None.
        """
        return self.model(**fields)
