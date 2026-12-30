"""Test launch agent behavior.

Run these cases with python -m unittest tests.scripts.test_launch_agent.

Class:
    LaunchAgentTests: Exercise launch agent behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import plistlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.launch_agent import LABEL, install
from tests.scripts.abstraction import IScriptTest


class LaunchAgentTests(IScriptTest, TestCase):
    """Exercise launch agent behavior.

    Attributes:
        None.

    Methods:
        test_install_requires_provisioning_and_never_overwrites_existing_agent() (None): Verify that install requires provisioning and never overwrites existing agent.

    Example:
        None.
    """

    def test_install_requires_provisioning_and_never_overwrites_existing_agent(self):
        """Verify that install requires provisioning and never overwrites existing agent.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with (
            TemporaryDirectory() as directory,
            patch.object(Path, "home", return_value=Path(directory)),
            patch("scripts.launch_agent.subprocess.run") as bootstrap,
        ):
            root = Path(directory) / "Library/Application Support/Alpha"
            with self.assertRaises(FileNotFoundError):
                install()
            bootstrap.assert_not_called()
            for filename in (
                "app/.venv/bin/python",
                "app/scripts/operate.py",
                "credentials.json",
                "data/warehouse.duckdb",
                "data/warehouse.duckdb.auth.sqlite3",
            ):
                path = root / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            install()
            agent = Path(directory) / "Library/LaunchAgents" / f"{LABEL}.plist"
            configuration = plistlib.loads(agent.read_bytes())
            self.assertEqual(configuration["WorkingDirectory"], str(root / "app"))
            self.assertEqual(configuration["ProgramArguments"][-2:], ["-m", "scripts.operate"])
            self.assertTrue(configuration["KeepAlive"])
            with self.assertRaises(FileExistsError):
                install()
            bootstrap.assert_called_once()
