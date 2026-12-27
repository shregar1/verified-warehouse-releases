from typing import Final

from fastapi.responses import JSONResponse

from constants.api.abstraction import IAPIConstant
from constants.api.agent_access import APIAgentAccess
from constants.api.definition.responses import APIResponses
from constants.api.description import APIDescription
from constants.api.operation_key import APIOperationKey
from constants.api.path import APIPath
from constants.api.summary import APISummary
from constants.api.tag import APITag
from constants.http import HTTPMethod, HTTPStatus
from constants.lookup.user_type import UserType
from dtos.middleware.api import APIDTO
from dtos.request.release.fetch import ReleaseFetchRequestDTO
from dtos.response.envelope import Envelope
from dtos.response.release.fetch import ReleaseFetchResponseDTO


class ReleaseAPI(IAPIConstant):
    RELEASE_FETCH: Final[APIDTO] = APIDTO(
        method=HTTPMethod.GET,
        path=APIPath.RELEASE_FETCH,
        summary=APISummary.RELEASE_FETCH,
        description=APIDescription.RELEASE_FETCH,
        tags=[APITag.RELEASE],
        request_model=ReleaseFetchRequestDTO,
        response_model=Envelope[ReleaseFetchResponseDTO],
        status_code=HTTPStatus.OK,
        deprecated=False,
        responses=APIResponses.RELEASE_FETCH,
        response_class=JSONResponse,
        operation_id=APIOperationKey.RELEASE_FETCH,
        openapi_extra={},
        user_types=[UserType.ADMIN, UserType.ENGINEER, UserType.ANALYST],
        agent_access=APIAgentAccess.EXTERNAL_READ,
    )

    @property
    def entity(self) -> str:
        return "ReleaseAPI"
