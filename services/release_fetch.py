from dtos.request.release.fetch import ReleaseFetchRequestDTO
from dtos.response.release.fetch import ReleaseFetchResponseDTO
from exceptions.app.warehouse.errors import WarehouseUnavailableError
from services.abstraction import IService


class ReleaseFetchService(IService):
    """Reads the active release. Nothing opens a warehouse yet, so it answers that it is unavailable."""

    async def run(self, request: ReleaseFetchRequestDTO) -> ReleaseFetchResponseDTO:
        raise WarehouseUnavailableError("No warehouse is open")
