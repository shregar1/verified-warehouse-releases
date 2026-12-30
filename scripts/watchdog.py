"""Independent check. Schedule every minute with a missed-heartbeat monitor.

Run python -m scripts.watchdog from the repository root.

Class:
    NoRedirect: Define no redirect behavior for HTTPRedirectHandler.

Method:
    check(status, now, minimum) (None): Validate the age, readiness, backup status and free space of the worker report.
    heartbeat(url) (None): Notify the configured HTTPS monitor after a successful health check.
    main() (int): Run the watchdog command using the supplied command-line options.

Var:
    None.

Example:
    >>> from scripts.watchdog import NoRedirect
    >>> from inspect import signature
    >>> 'args' in signature(NoRedirect.redirect_request).parameters
    True
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from scripts.abstraction import IScript


class NoRedirect(HTTPRedirectHandler, IScript):
    """Define no redirect behavior for HTTPRedirectHandler.

    Attributes:
        None.

    Methods:
        redirect_request(*args, **kwargs) (None): Process redirect request for NoRedirect.

    Example:
        >>> from scripts.watchdog import NoRedirect
        >>> from inspect import signature
        >>> 'args' in signature(NoRedirect.redirect_request).parameters
        True
    """

    def redirect_request(self, *args, **kwargs):
        """Process redirect request for NoRedirect.

        Args:
            args (tuple): Additional positional arguments.
            kwargs (dict): Additional keyword arguments.

        Returns:
            None.

        Raises:
            None.
        """
        return None


def check(status, now, minimum):
    """Validate the age, readiness, backup status and free space of the worker report.

    Args:
        status (Any): Outcome or current state of the operation.
        now (Any): Reference time for the check.
        minimum (int): Minimum.

    Returns:
        None.

    Raises:
        ValueError: Stale monitor. Worker unavailable. Backup failed. Low disk space.
    """
    checked = datetime.fromisoformat(status["checked"])
    if not 0 <= (now - checked).total_seconds() <= 180:
        raise ValueError("stale monitor")
    if status.get("ready") is not True or not status.get("release"):
        raise ValueError("worker unavailable")
    if status.get("backup_ok", True) is not True:
        raise ValueError("backup failed")
    if type(status["free_bytes"]) is not int or status["free_bytes"] < minimum:
        raise ValueError("low disk space")


def heartbeat(url):
    """Notify the configured HTTPS monitor after a successful health check.

    Args:
        url (str): Destination or resource address.

    Returns:
        None.

    Raises:
        ValueError: Invalid heartbeat endpoint. Heartbeat rejected.
    """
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
    """Run the watchdog command using the supplied command-line options.

    Args:
        None.

    Returns:
        int: Main result.

    Raises:
        ValueError: Invalid threshold.
    """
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
