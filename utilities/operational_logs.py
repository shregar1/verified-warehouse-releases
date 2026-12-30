"""One writer per log. The supervisor and worker rotate independently.

Import private_log from utilities.operational_logs.

Class:
    None.

Method:
    private_log(path, *, max_bytes=..., copies=6) (OwnerOnlyHandler): Return private log.

Var:
    None.

Example:
    >>> from utilities.operational_logs import private_log
    >>> from inspect import signature
    >>> 'path' in signature(private_log).parameters
    True
"""

from logging.handlers import RotatingFileHandler
from pathlib import Path


def private_log(path: Path, *, max_bytes=32 * 1024 * 1024, copies=6):
    """Return private log.

    Args:
        path (Path): Location of the target resource.
        max_bytes (int): Max bytes.
        copies (int): Copies.

    Returns:
        OwnerOnlyHandler: Private log result.

    Raises:
        None.
    """
    class OwnerOnlyHandler(RotatingFileHandler):
        """Define owner only handler behavior for RotatingFileHandler.

        Attributes:
            None.

        Methods:
            None.

        Example:
            None.
        """

        def _open(self):
            """Open owner only handler.

            Args:
                None.

            Returns:
                Any: Stream returned to the caller.

            Raises:
                None.
            """
            stream = super()._open()
            try:
                Path(self.baseFilename).chmod(0o600)
            except OSError:
                stream.close()
                raise
            return stream

    return OwnerOnlyHandler(path, maxBytes=max_bytes, backupCount=copies, encoding="utf-8")
