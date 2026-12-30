"""Single-process coordinator entry point."""

import signal

import uvicorn

from application import create_app
from configurations.runtime import settings
from configurations.transport import tls_options
from orchestrator.warehouse import Warehouse
from startup import bootstrap, configure_logging


def main():
    args, token, operator = settings()
    configure_logging()
    tls = tls_options(args.host)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    warehouse = Warehouse(args.db, args.scale)
    bootstrap(warehouse)
    app = create_app(warehouse, token, operator)
    # Until here SIGTERM ends the process at once, and the next start recovers. uvicorn handles both signals while it
    # serves, and a later one must not cut the exit short. There is no close(): a second Ctrl-C can return while a
    # refresh still runs, and closing under it hangs.
    for stop in (signal.SIGINT, signal.SIGTERM):
        signal.signal(stop, signal.SIG_IGN)
    # workers=1: the warehouse allows one process, whatever WEB_CONCURRENCY says.
    uvicorn.run(app, host=args.host, port=args.port, workers=1, limit_concurrency=64, access_log=False, proxy_headers=False, **tls)


if __name__ == "__main__":
    main()
