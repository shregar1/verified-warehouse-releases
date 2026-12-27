from utilities.abstraction import IUtility


class IWarehouseUtility(IUtility):
    """A rule of the warehouse, or state the coordinator keeps in memory. None of them opens the database."""

    @property
    def entity(self) -> str:
        return type(self).__name__
