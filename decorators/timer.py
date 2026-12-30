from functools import wraps

from decorators.abstraction import IDecorator


class TimerDecorator(IDecorator):
    """Time synchronous handlers with the shared request context and step logger."""

    def decorate(self, label: str):
        def decorator(handle):
            @wraps(handle)
            def timed(controller, *args, **kwargs):
                with self.step(handle.__module__, f"{label}.{controller.name}"):
                    return handle(controller, *args, **kwargs)

            return timed

        return decorator


timer = TimerDecorator().decorate
