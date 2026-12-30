from abstractions.abstraction import ILayer


class ExceptionLayer(ILayer):
    """Share tracing across application and HTTP exceptions."""
