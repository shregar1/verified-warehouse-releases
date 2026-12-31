"""Single-process coordinator entry point.

Run this entry point after configuring the application environment.

Class:
    None.

Method:
    main() (None): Run the main command using the supplied command-line options.

Var:
    None.

Example:
    None.
"""

import signal
import uvicorn

from app import Application
from configurations.runtime import settings
from configurations.transport import BoundedHTTPProtocol, tls_options
from services.warehouse import Warehouse
from startup import bootstrap, configure_logging


def main():
    """Run the main command using the supplied command-line options.

    Args:
        None.

    Returns:
        None.

    Raises:
        None.
    """
    args, token, operator = settings()
    configure_logging()
    tls = tls_options(args.host)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    bootstrap(warehouse)
    app = Application(warehouse, token, operator, max_in_flight=args.max_in_flight)
    # Until here SIGTERM ends the process at once, and the next start recovers. uvicorn handles both signals while it
    # serves, and a later one must not cut the exit short. There is no close(): a second Ctrl-C can return while a
    # refresh still runs, and closing under it hangs.
    for stop in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop, signal.SIG_IGN)
    # workers=1: the warehouse allows one process, whatever WEB_CONCURRENCY says.
    uvicorn.run(
        app, host=args.host, port=args.port, workers=1,
        http=BoundedHTTPProtocol, limit_concurrency=args.max_connections,
        access_log=False, proxy_headers=False, **tls,
    )


if __name__ == "__main__":
    main()
