from typing import Final

from constants.api.abstraction import IAPIConstant
from constants.api.action import APIAction
from constants.api.base_url import APIBaseURL
from constants.api.resource import APIResource
from constants.api.user import APIUser
from constants.api.version import APIVersion
from dtos.middleware.path import APIPathDTO


class APIPath(IAPIConstant):
    # One path for each API, grouped by its first part.

    # admin
    # "/api/v1/admin/document/{urn}/upload"
    ADMIN_DOCUMENT_UPLOAD: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        user=APIUser.ADMIN,
        resource=APIResource.DOCUMENT,
        parts=("{urn}",),
        action=APIAction.UPLOAD,
    )

    # "/api/v1/admin/maintenance/create"
    ADMIN_MAINTENANCE_CREATE: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        user=APIUser.ADMIN,
        resource=APIResource.MAINTENANCE,
        action=APIAction.CREATE,
    )

    # product
    # "/api/v1/product/list"
    PRODUCT_LIST: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.PRODUCT,
        action=APIAction.LIST,
    )
    # "/api/v1/product/{name}/fetch"
    PRODUCT_FETCH: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.PRODUCT,
        parts=("{name}",),
        action=APIAction.FETCH,
    )

    # release
    # "/api/v1/release/fetch"
    RELEASE_FETCH: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.RELEASE,
        action=APIAction.FETCH,
    )

    # run
    # "/api/v1/run/create"
    RUN_CREATE: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.RUN,
        action=APIAction.CREATE,
    )
    # "/api/v1/run/{urn}/fetch"
    RUN_FETCH: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.RUN,
        parts=("{urn}",),
        action=APIAction.FETCH,
    )
    # "/api/v1/run/list"
    RUN_LIST: Final[APIPathDTO] = APIPathDTO(
        base_url=APIBaseURL.API,
        version=APIVersion.V1,
        resource=APIResource.RUN,
        action=APIAction.LIST,
    )

    @property
    def entity(self) -> str:
        return "APIPath"
