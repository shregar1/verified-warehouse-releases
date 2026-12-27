from fastapi import Depends

from constants.api.definition import APIDefinition
from constants.layer.orchestrator import Orchestrator
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from dependencies.orchestrator import OrchestratorDependency
from dtos.request.release.fetch import ReleaseFetchRequestDTO
from dtos.response.envelope import Envelope
from dtos.response.release.fetch import ReleaseFetchResponseDTO
from orchestrator.api.v1.release_fetch import ReleaseFetchOrchestrator

_RELEASE_FETCH = Depends(OrchestratorDependency(Orchestrator.RELEASE_FETCH))


class ReleaseFetchController(IV1Controller):
    def __init__(self, release_fetch: ReleaseFetchOrchestrator = _RELEASE_FETCH):
        super().__init__()
        self.release_fetch = release_fetch

    @api(APIDefinition.RELEASE_FETCH)
    async def handle(self) -> Envelope[ReleaseFetchResponseDTO]:
        return await self.release_fetch.execute(ReleaseFetchRequestDTO())
