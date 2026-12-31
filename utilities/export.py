"""Stage a streaming export privately and publish a complete file without overwriting data.

Import ExportUtility from utilities.export.

Class:
    ExportUtility: Protect local exports from partial writes and concurrent overwrites.

Method:
    None.

Var:
    None.

Example:
    >>> from utilities.export import ExportUtility
    >>> callable(ExportUtility.destination)
    True
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from utilities.abstraction import IUtility


class ExportUtility(IUtility):
    """Publish one local export on the same filesystem as its destination.

    Attributes:
        None.

    Methods:
        destination(path) (Iterator): Yield a staging path for a streaming writer.

    Example:
        >>> from utilities.export import ExportUtility
        >>> callable(ExportUtility.destination)
        True
    """

    @staticmethod
    @contextmanager
    def destination(path: str | Path) -> Iterator[Path]:
        """Make a complete private file visible only after its writer succeeds.

        Args:
            path (str | Path): New file in a trusted operator-controlled directory.

        Returns:
            Iterator: A private path with the requested extension.

        Raises:
            ValueError: The requested format is unsupported.
            FileExistsError: A destination already exists or a concurrent writer won.
        """
        target = Path(path).absolute()
        suffix = target.suffix.lower()
        if suffix not in {".csv", ".json", ".parquet"}:
            raise ValueError("Use a .csv, .json or .parquet destination")
        if os.path.lexists(target):
            raise FileExistsError(target)
        with TemporaryDirectory(dir=target.parent, prefix=".export-") as directory:
            staging = Path(directory) / ("data" + suffix)
            yield staging
            staging.chmod(0o600)
            # A same-volume hard link publishes atomically and never replaces a file.
            os.link(staging, target)
