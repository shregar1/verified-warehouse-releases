from datetime import UTC, datetime

from fastapi import Depends

from constants.api.definition.responses import RELEASE_FETCH_KEY
from constants.api.message import APIMessage
from constants.layer.service import Service
from dependencies.service import ServiceDependency
from dtos.request.release.fetch import ReleaseFetchRequestDTO
from dtos.response.envelope import Envelope
from dtos.response.release.fetch import ReleaseFetchResponseDTO
from orchestrator.api.v1.abstraction import IV1Orchestrator
from services.release_fetch import ReleaseFetchService
from utilities.request.context import get_request_context

_SERVICE = Depends(ServiceDependency(Service.RELEASE_FETCH))


class ReleaseFetchOrchestrator(IV1Orchestrator):
    def __init__(self, service: ReleaseFetchService = _SERVICE):
        super().__init__()
        self.service = service

    async def execute(self, request: ReleaseFetchRequestDTO) -> Envelope[ReleaseFetchResponseDTO]:
        return Envelope[ReleaseFetchResponseDTO](
            data=await self.service.run(request),
            transaction_urn=get_request_context("urn"),
            reference_urn=get_request_context("reference_urn"),
            status="SUCCESS",
            response_key=RELEASE_FETCH_KEY,
            response_message=APIMessage.RELEASE_FETCHED,
            errors=[],
            timestamp=datetime.now(UTC),
        )
