"""Serve the API as the coordinator of the warehouse: one process with one server worker.

Nothing happens at import. run() reads the .env of the current directory, builds the application and
serves it until SIGTERM or SIGINT. An installed release, like any start with WAREHOUSE_ENV=production,
is served under the release policy. It ends with status 0 after a clean stop, 78 for an invalid
configuration, and the status the lifespan recorded when the start was refused.
"""

import os
import signal
from copy import deepcopy
from pathlib import Path
from types import FrameType
from typing import Any

import uvicorn
from dotenv import load_dotenv
from pymongo.errors import InvalidURI, PyMongoError
from uvicorn.config import LOGGING_CONFIG

from application import create_app
from constants.warehouse import ExitStatus
from production import production_app
from scripts.release_identity import installed_digest
from startup import logger

# How long a stop waits for the requests in progress. The unit's TimeoutStopSec is longer.
SHUTDOWN_SECONDS = 45


class CoordinatorServer(uvicorn.Server):
    """uvicorn's server, except that a signal ends the process at once until the server serves.

    Until then the lifespan may be building the first release, which can take minutes. The next start
    prunes what was left and builds it again.
    """

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        if not self.started:
            signal.signal(sig, signal.SIG_DFL)
            signal.raise_signal(sig)
        else:
            super().handle_exit(sig, frame)


def logging_config() -> dict[str, Any]:
    """uvicorn's logging, with the events of the warehouse beside it. Python would drop their INFO lines."""
    config = deepcopy(LOGGING_CONFIG)
    config["loggers"]["warehouse"] = {"handlers": ["default"], "level": "INFO", "propagate": False}
    return config


def run() -> None:
    try:
        load_dotenv(Path.cwd() / ".env")
        # An installed release keeps to the release policy whatever its settings say: one whose settings
        # lost WAREHOUSE_ENV=production stops instead of serving a development application.
        release = os.getenv("WAREHOUSE_ENV") == "production" or installed_digest() is not None
        app = production_app() if release else create_app()
        # Built now and not at the first call, so that a setting a middleware refuses is found here.
        app.middleware_stack = app.build_middleware_stack()
        host = os.getenv("HOST", "127.0.0.1")
        port = int(os.getenv("PORT", "8000"))
        if not 0 <= port <= 65535:
            raise ValueError("PORT must be from 0 to 65535")
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        # A MongoDB that did not answer is not a wrong setting, so the service may be started again. An
        # address that cannot be read is one.
        cause = error.__context__
        if isinstance(cause, PyMongoError) and not isinstance(cause, InvalidURI):
            raise
        logger.error(f"Invalid configuration: {error}")
        raise SystemExit(ExitStatus.CONFIGURATION) from None
    if os.getenv("WEB_CONCURRENCY"):
        logger.warning("WEB_CONCURRENCY is ignored: one coordinator owns the warehouse and has one worker")

    server = CoordinatorServer(
        uvicorn.Config(
            app,
            host=host,
            port=port,
            workers=1,
            proxy_headers=False,
            access_log=False,
            timeout_graceful_shutdown=SHUTDOWN_SECONDS,
            # An application that cannot start ends the process. It is never served without its lifespan.
            lifespan="on",
            # The prefix that an ingress strips before it forwards, as for uvicorn's own --root-path.
            root_path=os.getenv("UVICORN_ROOT_PATH", ""),
            log_config=logging_config(),
        )
    )
    logger.info(f"Starting on {host}:{port}")
    # uvicorn raises the signal again once it has shut down. As a KeyboardInterrupt the process then
    # ends with status 0 and not with that of the signal.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    except SystemExit:
        # uvicorn exits with 3 when the lifespan fails. A refusal to start records the status it means.
        if not getattr(app.state, "exit_status", None):
            raise
    if status := getattr(app.state, "exit_status", None):
        raise SystemExit(status)


if __name__ == "__main__":
    run()
