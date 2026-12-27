from typing import Final

from constants.api.abstraction import IAPIConstant
from dtos.middleware.payload import PayloadSizeDTO


class APISize(IAPIConstant):
    # A run is started with a small JSON body and no file. max_body_bytes holds only for a body sent as
    # JSON, text or a URL-encoded form, so the same limit is set for one sent as a file or a multipart
    # form, which would otherwise get the far larger global limits.
    RUN_CREATE: Final[PayloadSizeDTO] = PayloadSizeDTO(
        max_body_bytes=4 * 1024, max_file_bytes=4 * 1024, max_upload_bytes=4 * 1024, max_files=0
    )
    MAINTENANCE_CREATE: Final[PayloadSizeDTO] = PayloadSizeDTO(
        max_body_bytes=1024, max_file_bytes=1024, max_upload_bytes=1024, max_files=0
    )

    @property
    def entity(self) -> str:
        return "APISize"
