from typing import Final

from constants.api.abstraction import IAPIConstant
from dtos.middleware.description import APIDescriptionDTO


class MaintenanceDescription(IAPIConstant):
    MAINTENANCE_CREATE: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Starts a maintenance run that drops unused artifact tables, backs up the warehouse or checks "
            "its integrity."
        ),
        use_when="An administrator wants to run one of these jobs now instead of at its scheduled time.",
        avoid_when="The user wants new data. Start a release run instead.",
        before="Make a new UUID as request_urn and use it again only to repeat this exact request.",
        result="The accepted run, still RUNNING. Read the run by its URN to follow it.",
        effects=(
            "Pruning drops the tables that no release or reader needs, and a backup writes a new file. "
            "Only one maintenance run can be in progress at a time."
        ),
    )

    @property
    def entity(self) -> str:
        return "MaintenanceDescription"
