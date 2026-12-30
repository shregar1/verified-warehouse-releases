from types import MappingProxyType

from constants.api.definition import APIS
from dtos.response.envelope import Envelope
from factories.abstraction import IFactory


class DTOFactory(IFactory):
    """Share the declared response types, never the caller's data."""

    registry = MappingProxyType({api.operation_id: api.response_model for api in APIS})

    @classmethod
    @IFactory.step(__name__, "dto.get_class")
    def get_class(cls, operation):
        return Envelope[dict] if operation is None else cls.registry[operation]
