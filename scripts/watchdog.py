"""Independent check. Schedule every minute with a missed-heartbeat monitor."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from scripts.abstraction import IScript


class NoRedirect(HTTPRedirectHandler, IScript):
    def redirect_request(self, *args, **kwargs):
        return None


def check(status, now, minimum):
    checked = datetime.fromisoformat(status["checked"])
    if not 0 <= (now - checked).total_seconds() <= 180:
        raise ValueError("stale monitor")
    if status.get("ready") is not True or not status.get("release"):
        raise ValueError("worker unavailable")
    if not isinstance(status["free_bytes"], int) or status["free_bytes"] < minimum:
        raise ValueError("low disk space")


def heartbeat(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.fragment
    ):
        raise ValueError("invalid heartbeat endpoint")
    with build_opener(ProxyHandler({}), NoRedirect()).open(
        Request(url, data=b""), timeout=5
    ) as response:
        if not 200 <= response.status < 300:
            raise ValueError("heartbeat rejected")


def main():
    try:
        root = Path(
            os.getenv("ALPHA_ROOT", Path.home() / "Library/Application Support/Alpha")
        )
        status = json.loads((root / "status.json").read_text())
        minimum = int(os.getenv("ALPHA_MIN_FREE_BYTES", 2 * 1024**3))
        if minimum <= 0:
            raise ValueError("invalid threshold")
        check(status, datetime.now(timezone.utc), minimum)
        if url := os.getenv("ALPHA_HEARTBEAT_URL"):
            heartbeat(url)
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        # A heartbeat URL may contain credentials. Never print the exception.
        print(f"Alpha health check failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    print("Alpha health check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
