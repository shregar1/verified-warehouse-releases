"""Time synchronous handlers with the shared request context and step logger.

Import TimerDecorator, timer from decorators.timer.

Class:
    TimerDecorator: Time synchronous handlers with the shared request context and step logger.

Method:
    None.

Var:
    timer (Any): Timer.

Example:
    >>> from decorators.timer import TimerDecorator
    >>> from inspect import signature
    >>> 'label' in signature(TimerDecorator.decorate).parameters
    True
"""

from functools import wraps

from decorators.abstraction import IDecorator


class TimerDecorator(IDecorator):
    """Time synchronous handlers with the shared request context and step logger.

    Attributes:
        None.

    Methods:
        decorate(label) (Any): Record elapsed time around the decorated operation.

    Example:
        >>> from decorators.timer import TimerDecorator
        >>> from inspect import signature
        >>> 'label' in signature(TimerDecorator.decorate).parameters
        True
    """

    def decorate(self, label: str):
        """Record elapsed time around the decorated operation.

        Args:
            label (str): Display label.

        Returns:
            Any: Decorator returned to the caller.

        Raises:
            None.
        """
        def decorator(handle):
            """Record elapsed time around the decorated operation.

            Args:
                handle (Any): Handle.

            Returns:
                Any: Timed returned to the caller.

            Raises:
                None.
            """
            @wraps(handle)
            def timed(controller, *args, **kwargs):
                """Return timed.

                Args:
                    controller (Any): Controller.
                    args (tuple): Additional positional arguments.
                    kwargs (dict): Additional keyword arguments.

                Returns:
                    Any: Timed result.

                Raises:
                    None.
                """
                with self.step(handle.__module__, f"{label}.{controller.name}"):
                    return handle(controller, *args, **kwargs)

            return timed

        return decorator


timer = TimerDecorator().decorate
