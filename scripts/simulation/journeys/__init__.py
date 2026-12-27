from scripts.simulation.journeys.abstraction import IJourney
from scripts.simulation.journeys.warehouse import WarehouseJourney

JOURNEYS: tuple[IJourney, ...] = (WarehouseJourney(),)

__all__ = ["JOURNEYS", "IJourney"]
