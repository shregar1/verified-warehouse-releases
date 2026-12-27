from constants.api.definition import APIDefinition
from constants.exception import ExceptionKey
from dtos.simulation import CaseDTO
from scripts.simulation.journeys.abstraction import IJourney


class WarehouseJourney(IJourney):
    name = "Read the active release"

    def cases(self) -> tuple[CaseDTO, ...]:
        fetch = {"api": APIDefinition.RELEASE_FETCH}
        return (
            CaseDTO(name="requires sign-in", status=401, **fetch),
            CaseDTO(
                name="answers that no warehouse is open",
                headers={"Authorization": "Bearer {admin_token}"},
                status=503,
                expect={"status": "FAILED", "responseKey": ExceptionKey.WAREHOUSE_UNAVAILABLE},
                **fetch,
            ),
        )
