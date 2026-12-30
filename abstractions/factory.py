from abstractions.abstraction import ILayer


class FactoryLayer(ILayer):
    """Construct registered components using request-scoped dependencies."""
