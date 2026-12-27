from controllers.api.v1.abstraction import IV1Controller
from controllers.api.v1.release_fetch import ReleaseFetchController

# The controllers of the warehouse API, in the order application.py registers them.
CONTROLLERS: tuple[type[IV1Controller], ...] = (ReleaseFetchController,)

__all__ = ["CONTROLLERS", "IV1Controller"]
