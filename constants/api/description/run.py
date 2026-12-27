from typing import Final

from constants.api.abstraction import IAPIConstant
from constants.warehouse import WarehouseLimit
from dtos.middleware.description import APIDescriptionDTO


class RunDescription(IAPIConstant):
    RUN_CREATE: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Starts a release run that brings the data products up to date. What is out of date is rebuilt "
            "with everything built from it, verified and published together as one new release. If all are "
            "current, the run ends UNCHANGED."
        ),
        use_when="The user wants fresh data for products their squad owns.",
        avoid_when=(
            "The user only wants to know how an earlier run went: read that run. After a lost answer, "
            "send the same request again instead of a new one."
        ),
        before=(
            "Make a new UUID as request_urn and use it again only to repeat this exact request. Name "
            "products of one squad, from the product list."
        ),
        result=(
            "The accepted run, still RUNNING. Read the run by its URN until it is PUBLISHED, UNCHANGED or "
            "FAILED."
        ),
        effects=(
            "Builds tables and may publish a new release that every reader sees. Only one release run can "
            "be in progress at a time."
        ),
    )
    RUN_FETCH: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does=(
            "Reads one run of the warehouse: its status, the release it published, its error code and "
            "what it did for each product."
        ),
        use_when="The user wants to follow a run that was started, or to learn why it failed.",
        avoid_when="The user wants to see several runs. List the runs instead.",
        before="Take the run URN from the answer that started the run, or from the run list.",
        result=(
            f"The run. With wait_seconds the answer waits up to {WarehouseLimit.RUN_WAIT_SECONDS_MAX} "
            "seconds for the run to end."
        ),
    )
    RUN_LIST: Final[APIDescriptionDTO] = APIDescriptionDTO(
        does="Lists warehouse runs, newest first, with their status, release and error code.",
        use_when="The user wants the recent releases and maintenance, or a run whose URN they do not have.",
        avoid_when="The user already has the URN of the run. Read that run instead.",
        result="A page of runs, filtered by status or kind if asked. Limit and offset page through them.",
    )

    @property
    def entity(self) -> str:
        return "RunDescription"
