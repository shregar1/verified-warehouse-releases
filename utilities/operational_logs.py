"""One writer per log. The supervisor and worker rotate independently."""

from logging.handlers import RotatingFileHandler
from pathlib import Path


def private_log(path: Path, *, max_bytes=32 * 1024 * 1024, copies=6):
    class OwnerOnlyHandler(RotatingFileHandler):
        def _open(self):
            stream = super()._open()
            try:
                Path(self.baseFilename).chmod(0o600)
            except OSError:
                stream.close()
                raise
            return stream

    return OwnerOnlyHandler(path, maxBytes=max_bytes, backupCount=copies, encoding="utf-8")
