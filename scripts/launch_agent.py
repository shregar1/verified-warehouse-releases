"""Install the Alpha launch agent after provisioning the private service directory.

Import install, LABEL from scripts.launch_agent.

Class:
    None.

Method:
    install() (None): Check required paths and install the per-user macOS service definition.

Var:
    LABEL (str): Named value for label.

Example:
    >>> from scripts.launch_agent import install
    >>> callable(install)
    True
"""

import os
import plistlib
import subprocess
from pathlib import Path

LABEL = "com.alpha.verified-warehouse"


def install():
    """Check required paths and install the per-user macOS service definition.

    Args:
        None.

    Returns:
        None.

    Raises:
        FileNotFoundError: When not path.is_file() evaluates to true.
    """
    root = Path.home() / "Library/Application Support/Alpha"
    app = root / "app"
    python = app / ".venv/bin/python"
    for path in (python, app / "scripts/operate.py", root / "credentials.json",
                 root / "data/warehouse.duckdb", root / "data/warehouse.duckdb.auth.sqlite3"):
        if not path.is_file():
            raise FileNotFoundError(path)
    agent = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
    agent.parent.mkdir(exist_ok=True)
    (root / "logs").mkdir(mode=0o700, exist_ok=True)
    with agent.open("xb") as stream:
        plistlib.dump({
            "Label": LABEL,
            "ProgramArguments": [str(python), "-u", "-m", "scripts.operate"],
            "WorkingDirectory": str(app),
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 20,
            "ExitTimeOut": 105,
            "StandardOutPath": str(root / "logs/bootstrap.log"),
            "StandardErrorPath": str(root / "logs/bootstrap.log"),
        }, stream)
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(agent)], check=True)


if __name__ == "__main__":
    os.umask(0o077)
    install()
