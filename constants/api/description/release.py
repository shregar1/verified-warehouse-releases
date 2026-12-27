from typing import Final

from constants.api.abstraction import IAPIConstant
from dtos.middleware.description import APIDescriptionDTO


class ReleaseDescription(IAPIConstant):
    RELEASE_FETCH: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Reads the active release: its number, the release it replaced, when it was published and "
            "the artifact of every data product in it."
        ),
        use_when="The user asks which release is live, when it was published or what it holds.",
        avoid_when="The user wants the data itself. Read the product instead.",
        result="The manifest of the active release. Before the first release, an error that there is none.",
    )

    @property
    def entity(self) -> str:
        return "ReleaseDescription"
