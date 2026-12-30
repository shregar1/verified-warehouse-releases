from dtos.orchestrator.abstraction import IOrchestratorDTO
from dtos.response.payloads import Release


class ProductInput(IOrchestratorDTO):
    name: str


class RefreshInput(IOrchestratorDTO):
    products: tuple[str, ...]


class RefreshResult(IOrchestratorDTO):
    release: Release
    replayed: bool
