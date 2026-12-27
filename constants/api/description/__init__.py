from constants.api.description.document import DocumentDescription
from constants.api.description.maintenance import MaintenanceDescription
from constants.api.description.product import ProductDescription
from constants.api.description.release import ReleaseDescription
from constants.api.description.run import RunDescription


class APIDescription(
    DocumentDescription,
    ProductDescription,
    ReleaseDescription,
    RunDescription,
    MaintenanceDescription,
):
    @property
    def entity(self) -> str:
        return "APIDescription"
