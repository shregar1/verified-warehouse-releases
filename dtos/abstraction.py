from abstractions.dto import DTOLayer


class IDTO(DTOLayer):
    @property
    def entity(self) -> str:
        return type(self).__name__
