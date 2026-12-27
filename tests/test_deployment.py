import asyncio
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import traceback
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
import yaml
from dotenv import dotenv_values

import main
import production
from application import create_app
from configurations.runtime import Settings
from constants.api.definition import APIDefinition
from constants.api.path import APIPath
from constants.layer.agent import IN_PROCESS_AGENTS, Agent
from constants.warehouse import ExitStatus
from deploy import release
from dtos.response.release.fetch import ReleaseFetchResponseDTO
from dtos.response.run.fetch import RunResponseDTO
from production import production_settings
from scripts import verify_release
from scripts.verify_release import staging_url

ROOT = Path(__file__).resolve().parents[1]
SIGNALS = pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT], ids=["SIGTERM", "SIGINT"])


# The coordinator's entry point around an application whose lifespan behaves as the test says. It marks
# how far the lifespan got in files of the current directory, each line the process that wrote it.
COORDINATOR = """
import asyncio, logging, os, sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request

import main

behaviour = sys.argv[1]


def mark(name):
    with Path(name).open("a") as file:
        file.write(f"{os.getpid()}\\n")


@asynccontextmanager
async def lifespan(app):
    mark("opening")
    try:
        if behaviour.startswith("refuse:"):
            app.state.exit_status = int(behaviour.removeprefix("refuse:"))
        if behaviour.startswith("refuse") or behaviour == "crash":
            raise RuntimeError("the start is refused")
        if behaviour == "slow":
            await asyncio.sleep(60)
        if behaviour == "fenced":
            app.state.exit_status = 75
        logging.getLogger("warehouse").info("PUBLISHED a release")
        mark("started")
        yield
    finally:
        mark("closed")


class Broken:
    def __init__(self, app):
        raise RuntimeError("the middleware stack cannot be built")


app = FastAPI(lifespan=lifespan)
if behaviour == "broken":
    app.add_middleware(Broken)


@app.get("/")
def facts(request: Request):
    return {"client": request.client.host, "root_path": request.scope["root_path"]}


main.create_app = lambda: app
main.run()
"""


def child_environment(directory: Path, **settings: str) -> dict[str, str]:
    """What a child of a test sees: this code, no configuration of the host and no other variables."""
    configs = directory / "configs"
    configs.mkdir(exist_ok=True)
    return {
        "HOME": str(directory),
        "PATH": os.defpath,
        "PYTHONPATH": str(ROOT),
        "WAREHOUSE_CONFIG_DIR": str(configs),
        **settings,
    }


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def coordinator(tmp_path):
    """Start the coordinator around the stub application, and stop whatever a test leaves running."""
    (tmp_path / "coordinator.py").write_text(COORDINATOR)
    children = []
    with (tmp_path / "log").open("w") as log:

        def start(behaviour: str, **settings: str) -> tuple[subprocess.Popen, int]:
            port = free_port()
            child = subprocess.Popen(
                [sys.executable, "coordinator.py", behaviour],
                cwd=tmp_path,
                env=child_environment(tmp_path, PORT=str(port), **settings),
                stdout=log,
                stderr=log,
            )
            children.append(child)
            return child, port

        yield start
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=30)


def wait_until(condition, child: subprocess.Popen, seconds: float = 30) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert child.poll() is None, "the coordinator ended early"
        assert time.monotonic() < deadline, "the coordinator took too long"
        time.sleep(0.02)


def serves(port: int, path: str = "/") -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}{path}", trust_env=False, timeout=5).status_code == 200
    except httpx.TransportError:
        return False


def run_coordinator(directory: Path, **settings: str) -> subprocess.CompletedProcess:
    """Run the coordinator itself, with the application that its settings build."""
    return subprocess.run(
        [sys.executable, "-m", "main"],
        cwd=directory,
        env=child_environment(directory, **{"PORT": str(free_port()), **settings}),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@SIGNALS
def test_serving_coordinator_stops_with_status_0_and_closes_its_lifespan(coordinator, tmp_path, sig):
    child, port = coordinator("serve", WEB_CONCURRENCY="4", UVICORN_ROOT_PATH="/warehouse")
    wait_until(lambda: serves(port), child)
    facts = httpx.get(
        f"http://127.0.0.1:{port}/", headers={"X-Forwarded-For": "203.0.113.9"}, trust_env=False, timeout=5
    )
    child.send_signal(sig)
    assert child.wait(timeout=30) == 0
    assert (tmp_path / "closed").exists()
    # One worker process, whatever the environment asks for, which reads no forwarded address.
    assert (tmp_path / "opening").read_text().split() == [str(child.pid)]
    assert facts.json() == {"client": "127.0.0.1", "root_path": "/warehouse"}
    log = (tmp_path / "log").read_text()
    assert "WEB_CONCURRENCY is ignored" in log
    assert "PUBLISHED a release" in log  # the events of the warehouse are logged
    assert '"GET ' not in log  # and no access log is written


@SIGNALS
def test_signal_before_the_coordinator_serves_ends_it_at_once(coordinator, tmp_path, sig):
    child, _ = coordinator("slow")
    wait_until((tmp_path / "opening").exists, child)
    child.send_signal(sig)
    # The start has a minute left, so an end within seconds did not wait for it.
    assert child.wait(timeout=10) == -sig
    assert not (tmp_path / "started").exists() and not (tmp_path / "closed").exists()


@pytest.mark.parametrize(
    "behaviour, status",
    [("refuse:75", 75), ("refuse:78", 78), ("refuse:0", 3), ("crash", 3), ("broken", 78)],
)
def test_start_that_fails_ends_with_its_status(coordinator, tmp_path, behaviour, status):
    child, _ = coordinator(behaviour)
    # A failed start is never served and never passes for a clean stop. A middleware that refuses its
    # settings is a configuration error, found before the server starts.
    assert child.wait(timeout=30) == status
    assert not (tmp_path / "started").exists()


def test_status_recorded_while_serving_outlives_a_clean_stop(coordinator, tmp_path):
    child, port = coordinator("fenced")
    wait_until(lambda: serves(port), child)
    child.send_signal(signal.SIGTERM)
    assert child.wait(timeout=30) == 75
    assert (tmp_path / "closed").exists()


# Everything a production boot asks of its settings but the metrics token and the stage.
PRODUCTION = {
    "WAREHOUSE_ENV": "production",
    "JWT_SECRET": "a" * 48,
    "JWT_REFRESH_SECRET": "b" * 48,
    "WAREHOUSE_DATABASE": "/var/lib/warehouse/warehouse.duckdb",
    "WAREHOUSE_MEMORY_LIMIT": "1GB",
    "WAREHOUSE_LOCAL_DIR": "/var/lib/warehouse",
}


@pytest.mark.parametrize(
    "settings, message",
    [
        (PRODUCTION, "METRICS_TOKEN"),
        ({"WAREHOUSE_ENV": "prod"}, "WAREHOUSE_ENV must be"),
        ({"PORT": "http"}, "'http'"),
        ({"PORT": "70000"}, "PORT must be"),
        # Read by a middleware, which Starlette would otherwise build only once the server runs.
        ({"PAYLOAD_MAX_BODY_BYTES": "4kb"}, "PAYLOAD_MAX_BODY_BYTES"),
        # An address MongoDB cannot read, unlike one that does not answer. The @ is not escaped.
        ({"MONGO_URL": "mongodb://user:p@ss@127.0.0.1:9"}, "InvalidURI"),
    ],
    ids=[
        "release-without-a-metrics-token",
        "unknown-environment",
        "port",
        "port-out-of-range",
        "setting-of-a-middleware",
        "malformed-mongodb-address",
    ],
)
def test_invalid_configuration_ends_with_status_78(tmp_path, settings, message):
    result = run_coordinator(tmp_path, **settings)
    assert result.returncode == ExitStatus.CONFIGURATION, result.stderr
    assert "Invalid configuration" in result.stderr and message in result.stderr
    assert "Traceback" not in result.stderr


def test_configuration_file_that_cannot_be_read_ends_the_start_with_status_78(tmp_path):
    # A directory in its place fails for every account, root included.
    (tmp_path / "configs" / "auth" / "agent" / "config.json").mkdir(parents=True)
    result = run_coordinator(tmp_path)
    assert result.returncode == ExitStatus.CONFIGURATION, result.stderr
    assert "Invalid configuration" in result.stderr and "config.json" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("settings", [{}, {"WAREHOUSE_ENV": "development"}], ids=["lost", "development"])
def test_installed_release_is_never_served_as_a_development_application(tmp_path, settings):
    # deploy/release.py marks an installation with the digest of its bundle. There the release policy
    # holds although runtime.env no longer says production.
    (tmp_path / "warehouse-release.sha256").write_text("a" * 64)
    program = (
        "import sys, main\n"
        "sys.prefix = sys.argv[1]\n"
        "main.CoordinatorServer.run = lambda self: print('served', self.config.app.openapi_url)\n"
        "main.run()\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", program, str(tmp_path)],
        cwd=tmp_path,
        env=child_environment(tmp_path, **settings),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == ExitStatus.CONFIGURATION, result.stdout + result.stderr
    assert "Release requires WAREHOUSE_ENV=production" in result.stderr
    assert "served" not in result.stdout


def test_coordinator_serves_the_application_it_built(tmp_path):
    port = free_port()
    with (tmp_path / "log").open("w") as log:
        child = subprocess.Popen(
            [sys.executable, "-m", "main"],
            cwd=tmp_path,
            env=child_environment(tmp_path, PORT=str(port)),
            stdout=log,
            stderr=log,
        )
        try:
            wait_until(lambda: serves(port, "/health"), child)
            child.send_signal(signal.SIGTERM)
            assert child.wait(timeout=30) == 0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=30)


def test_agent_credential_of_an_in_process_agent_ends_the_start_without_printing_keys(tmp_path):
    folder = tmp_path / "configs" / "auth" / "agent"
    folder.mkdir(parents=True)
    agent = {
        "key_hash": "b" * 64,
        "access": {"read": True, "write": False, "delete": False},
        "tags": ["RELEASE"],
    }
    config = {"mcp_key_hash": "a" * 64, "agents": {Agent.JANITOR: agent}}
    (folder / "config.json").write_text(json.dumps(config))
    result = run_coordinator(tmp_path)
    assert result.returncode == ExitStatus.CONFIGURATION, result.stderr
    assert "cannot have a key" in result.stderr
    assert "a" * 64 not in result.stderr and "b" * 64 not in result.stderr


def test_unreachable_config_store_is_not_reported_as_a_wrong_setting(tmp_path):
    # Status 78 keeps the unit stopped. An unanswered MongoDB must let it start the service again.
    result = run_coordinator(tmp_path, MONGO_URL="mongodb://127.0.0.1:9")
    assert result.returncode == 1, result.stderr
    assert "The config collection could not be read" in result.stderr
    assert "Invalid configuration" not in result.stderr


def run_python(directory: Path, program: str, **settings: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-c", program],
        cwd=directory,
        env=child_environment(directory, **settings),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return result.stdout.split()


def test_importing_the_entry_point_builds_no_application(tmp_path):
    (tmp_path / ".env").write_text("FROM_CURRENT=current\n")
    program = (
        "import os, application, production\n"
        "application.create_app = production.production_app = lambda *args, **kwargs: print('built')\n"
        "import main\n"
        "print(os.environ.get('FROM_CURRENT', '-'))\n"
    )
    assert run_python(tmp_path, program) == ["-"]


@pytest.mark.parametrize(
    "environment, factory", [("development", "create_app"), ("production", "production_app")]
)
def test_coordinator_serves_the_factory_of_its_environment_with_one_worker(tmp_path, environment, factory):
    program = (
        "import main\n"
        "from fastapi import FastAPI\n"
        "main.create_app = lambda: print('create_app') or FastAPI()\n"
        "main.production_app = lambda: print('production_app') or FastAPI()\n"
        "main.CoordinatorServer.run = lambda self: print(\n"
        "    self.config.workers, self.config.lifespan, self.config.timeout_graceful_shutdown\n"
        ")\n"
        "main.run()\n"
    )
    ran = run_python(tmp_path, program, WAREHOUSE_ENV=environment, WEB_CONCURRENCY="8")
    assert ran == [factory, "1", "on", "45"]


def unit(name: str) -> dict[str, dict[str, list[str]]]:
    """The settings of a systemd unit by section and name."""
    sections: dict[str, dict[str, list[str]]] = {}
    for line in (ROOT / "deploy" / name).read_text().splitlines():
        if line.startswith("["):
            section = sections.setdefault(line.strip("[]"), {})
        elif line and not line.startswith("#"):
            key, _, value = line.partition("=")
            section.setdefault(key, []).append(value)
    return sections


def test_service_unit_runs_the_coordinator_and_keeps_its_state():
    service = unit("warehouse.service")
    settings = service["Service"]
    assert settings["ExecStart"] == ["/srv/warehouse/current/bin/python -I -m main"]
    assert settings["EnvironmentFile"] == ["/etc/warehouse/runtime.env"]
    assert settings["StateDirectory"] == ["warehouse"]
    # The unit states the release policy. runtime.env overrides it, so it only fills a lost setting in.
    assert settings["Environment"] == ["HOME=/var/lib/warehouse", "WAREHOUSE_ENV=production"]
    # A configuration error is not restarted, and a coordinator that keeps failing is left stopped.
    assert settings["Restart"] == ["on-failure"]
    assert settings["RestartPreventExitStatus"] == [str(ExitStatus.CONFIGURATION)]
    assert (service["Unit"]["StartLimitIntervalSec"], service["Unit"]["StartLimitBurst"]) == (["300"], ["5"])
    # systemd waits longer than the coordinator takes to stop.
    assert int(settings["TimeoutStopSec"][0]) > main.SHUTDOWN_SECONDS
    for key in ("PrivateTmp", "NoNewPrivileges", "ProtectHome"):
        assert settings[key] == ["true"]
    assert settings["ProtectSystem"] == ["strict"] and settings["UMask"] == ["0077"]


def test_catalog_check_runs_an_installed_release_as_the_service_account():
    check = unit("warehouse-check@.service")["Service"]
    service = unit("warehouse.service")["Service"]
    assert check["Type"] == ["oneshot"]
    assert check["ExecStart"] == ["/srv/warehouse/%i/bin/python -I -m scripts.init --check"]
    assert check["WorkingDirectory"] == ["/srv/warehouse/%i"]
    # The same account, settings and state directory as the coordinator, or it would check something else.
    for key in ("User", "Group", "EnvironmentFile", "StateDirectory", "Environment", "UMask"):
        assert check[key] == service[key]
    assert release.CHECK_UNIT.format("abc-1") == "warehouse-check@abc-1.service"


def test_mcp_template_runs_one_managed_worker_for_each_agent():
    worker = unit("warehouse-mcp@.service")["Service"]
    assert worker["ExecStart"] == ["/srv/warehouse-mcp/%i/current/bin/python -I -m mcp_server"]
    assert worker["WorkingDirectory"] == ["/srv/warehouse-mcp/%i/current"]
    assert worker["EnvironmentFile"] == ["/etc/warehouse/mcp-%i.env"]
    assert worker["User"] == ["warehouse-mcp"]
    assert not (ROOT / "deploy" / "warehouse-mcp.service").exists()


def test_every_external_agent_and_no_other_can_have_a_worker():
    agents = {value for name, value in vars(Agent).items() if name.isupper()}
    assert set(release.MCP_AGENTS) == agents - IN_PROCESS_AGENTS


def candidate(root: Path, name: str):
    destination = root / name
    (destination / "bin").mkdir(parents=True)
    (destination / "bin/python").touch()
    (destination / "warehouse-release.sha256").write_text("a" * 64)
    return destination


@pytest.fixture
def staging_host(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "CONFIG", tmp_path)
    (tmp_path / "runtime.env").write_text("WAREHOUSE_STAGE=staging\n")


@pytest.fixture
def systemctl(monkeypatch):
    """Record the commands the controller runs. The catalog checks of the releases named here fail, and
    the controller is interrupted once in each command of `interrupted` and sent SIGTERM once in each of
    `terminated`."""
    host = SimpleNamespace(commands=[], incompatible=set(), interrupted=set(), terminated=set())

    def run(*args):
        command = tuple(str(argument) for argument in args)
        host.commands.append(command)
        if command in host.interrupted:
            host.interrupted.remove(command)
            raise KeyboardInterrupt
        if command in host.terminated:
            host.terminated.remove(command)
            signal.raise_signal(signal.SIGTERM)
        failing = {("systemctl", "start", release.CHECK_UNIT.format(name)) for name in host.incompatible}
        if command in failing:
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(release, "run", run)
    return host


def check_of(installed: Path) -> tuple[str, ...]:
    return ("systemctl", "start", release.CHECK_UNIT.format(installed.name))


STOP = ("systemctl", "stop", "warehouse.service")


@pytest.mark.parametrize("stage", ["restart", "smoke", "success"])
def test_activation_failure_restores_last_release(tmp_path, monkeypatch, stage, staging_host, systemctl):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    events = []

    def restart(installed, target_stage, activation_seconds):
        assert installed == current.resolve() and target_stage == "staging"
        events.append(current.resolve())
        if stage == "restart" and current.resolve() == new:
            raise RuntimeError("unavailable")

    def smoke():
        if stage == "smoke":
            raise RuntimeError("bad release")

    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", restart)
    if stage == "success":
        release.activate(tmp_path, new, "staging", smoke)
        assert current.resolve() == new and (tmp_path / "previous").resolve() == old
        release.activate(tmp_path, (tmp_path / "previous").resolve(), "staging", lambda: None)
        assert systemctl.commands == []
    else:
        with pytest.raises(RuntimeError):
            release.activate(tmp_path, new, "staging", smoke)
        # The service stops, the previous release checks the catalog, and only then is it started.
        assert systemctl.commands == [STOP, check_of(old)]
    assert events == [new, old]
    assert current.resolve() == old


def test_failed_activation_keeps_the_new_release_when_the_previous_cannot_open_the_catalog(
    tmp_path, monkeypatch, staging_host, systemctl
):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    systemctl.incompatible.add("old")
    started = []

    def restart(installed, *_):
        started.append(installed)
        raise RuntimeError("the new release failed its check")

    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", restart)
    with pytest.raises(RuntimeError, match="restore the backup") as failure:
        release.activate(tmp_path, new, "staging", lambda: None)
    assert "the new release failed its check" in "".join(traceback.format_exception(failure.value))
    assert started == [new]
    assert current.resolve() == new and (tmp_path / "previous").resolve() == old
    assert systemctl.commands[-3:] == [
        check_of(old),
        ("systemctl", "reset-failed", "warehouse.service"),
        ("systemctl", "start", "warehouse.service"),
    ]


def test_restoration_message_survives_a_current_release_that_no_longer_starts(tmp_path, monkeypatch):
    def run(*args):
        if args[1] == "start":
            raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(release, "run", run)
    with pytest.raises(RuntimeError, match="restore the backup"):
        release.require_catalog(tmp_path / "old")


@pytest.mark.parametrize("compatible", [True, False], ids=["compatible", "incompatible"])
def test_rollback_checks_the_catalog_before_it_starts_the_previous_release(
    tmp_path, monkeypatch, staging_host, systemctl, compatible
):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(new)
    if not compatible:
        systemctl.incompatible.add("old")
    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", lambda installed, *_: systemctl.commands.append(("restart",)))
    if compatible:
        release.activate(tmp_path, old, "staging", lambda: None, rollback=True)
        assert systemctl.commands == [STOP, check_of(old), ("restart",)]
        assert current.resolve() == old
    else:
        with pytest.raises(RuntimeError, match="cannot open the warehouse catalog"):
            release.activate(tmp_path, old, "staging", lambda: None, rollback=True)
        # The running release is started again, and the previous one never.
        assert ("restart",) not in systemctl.commands
        assert systemctl.commands[-1] == ("systemctl", "start", "warehouse.service")
        assert current.resolve() == new


# What follows an interrupted catalog check: it is stopped, or it would keep the database, and the
# current release is started again.
def after_interrupt(installed: Path) -> list[tuple[str, ...]]:
    return [
        ("systemctl", "stop", release.CHECK_UNIT.format(installed.name)),
        ("systemctl", "reset-failed", "warehouse.service"),
        ("systemctl", "start", "warehouse.service"),
    ]


@pytest.mark.parametrize("moment", ["stopping", "checking"])
def test_interrupted_rollback_leaves_the_current_release_running(
    tmp_path, monkeypatch, staging_host, systemctl, moment
):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(new)
    systemctl.interrupted.add(STOP if moment == "stopping" else check_of(old))
    restart = Mock()
    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", restart)
    with pytest.raises(KeyboardInterrupt):
        release.activate(tmp_path, old, "staging", lambda: None, rollback=True)
    checked = [check_of(old)] if moment == "checking" else []
    assert systemctl.commands == [STOP, *checked, *after_interrupt(old)]
    restart.assert_not_called()
    assert current.resolve() == new


def test_interrupted_restoration_leaves_the_new_release_running(
    tmp_path, monkeypatch, staging_host, systemctl
):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    systemctl.interrupted.add(check_of(old))
    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", Mock(side_effect=RuntimeError("the new release failed")))
    with pytest.raises(KeyboardInterrupt):
        release.activate(tmp_path, new, "staging", lambda: None)
    assert systemctl.commands == [STOP, check_of(old), *after_interrupt(old)]
    assert current.resolve() == new and (tmp_path / "previous").resolve() == old


@pytest.mark.parametrize("moment", ["stopping", "checking"])
def test_terminated_rollback_leaves_the_current_release_running(
    tmp_path, monkeypatch, staging_host, systemctl, moment
):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(new)
    systemctl.terminated.add(STOP if moment == "stopping" else check_of(old))
    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", Mock())

    def ignore(*_):
        pass

    # Stands for the default action, which would end this process instead of letting the test fail.
    previous = signal.signal(signal.SIGTERM, ignore)
    try:
        with pytest.raises(KeyboardInterrupt):
            release.activate(tmp_path, old, "staging", lambda: None, rollback=True)
        assert signal.getsignal(signal.SIGTERM) is ignore
    finally:
        signal.signal(signal.SIGTERM, previous)
    checked = [check_of(old)] if moment == "checking" else []
    assert systemctl.commands == [STOP, *checked, *after_interrupt(old)]
    release.restart.assert_not_called()
    assert current.resolve() == new


def command_line(monkeypatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["release.py", *arguments])


def test_rollback_action_checks_the_catalog_and_passes_the_activation_window(
    tmp_path, monkeypatch, staging_host
):
    old = candidate(tmp_path, "old")
    (tmp_path / "previous").symlink_to(old)
    activate = Mock()
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "activate", activate)
    command_line(monkeypatch, "rollback", "--stage", "staging", "--activation-seconds", "600")
    release.main()
    activate.assert_called_once_with(tmp_path, old.resolve(), "staging", ANY, 600, rollback=True)


@pytest.mark.parametrize(
    "line, migrated",
    [
        ("", False),
        ("DATABASE_URL=", False),
        ('DATABASE_URL=""', False),
        ("DATABASE_URL= # none on this host", False),
        ("# DATABASE_URL=postgresql://db.test/warehouse", False),
        ("DATABASE_URL=postgresql://db.test/warehouse", True),
        ("export DATABASE_URL='postgresql://db.test/warehouse'", True),
    ],
)
def test_deploy_migrates_postgresql_only_when_the_host_has_one(
    tmp_path, monkeypatch, staging_host, systemctl, line, migrated
):
    (tmp_path / "runtime.env").write_text(f"WAREHOUSE_STAGE=staging\n{line}\n")
    new = candidate(tmp_path, "new")
    modes = []
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "install", Mock(return_value=new))
    monkeypatch.setattr(release, "verify", lambda installed, stage, mode, seconds=None: modes.append(mode))
    monkeypatch.setattr(release, "activate", Mock())
    command_line(monkeypatch, "staging", str(tmp_path), "--digest", "a" * 64)
    release.main()
    assert any("migrations" in command for command in systemctl.commands) == migrated
    assert modes == ["config", "preflight"]


def test_activation_window_reaches_the_running_and_smoke_checks(
    tmp_path, monkeypatch, staging_host, systemctl
):
    new = candidate(tmp_path, "new")
    checks = []
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "install", Mock(return_value=new))
    monkeypatch.setattr(
        release, "verify", lambda installed, stage, mode, seconds=None: checks.append((mode, seconds))
    )
    command_line(monkeypatch, "staging", str(tmp_path), "--digest", "a" * 64, "--activation-seconds", "900")
    release.main()
    assert checks[-2:] == [("running", 900), ("smoke", 900)]


def test_checks_receive_the_activation_window_only_when_one_is_given(tmp_path, monkeypatch, systemctl):
    monkeypatch.setattr(release, "CONFIG", tmp_path)
    release.verify(tmp_path, "staging", "smoke", 600)
    release.verify(tmp_path, "staging", "running")
    smoke, running = systemctl.commands
    assert smoke[-6:] == (
        "--stage",
        "staging",
        "--staging-file",
        str(tmp_path / "smoke.env"),
        "--activation-seconds",
        "600",
    )
    assert "--activation-seconds" not in running


def test_checksum_mismatch_never_installs(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    for file in [
        "verified_warehouse-0.1-py3-none-any.whl",
        "SHA256SUMS",
        "requirements.txt",
        "requirements-mcp.txt",
    ]:
        (tmp_path / file).write_text("wrong")
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path)
    installer.assert_not_called()


def test_production_preflight_requires_explicit_settings(monkeypatch):
    for name in ("DATABASE_URL", "REDIS_URL", "RATE_LIMIT_REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    # A development build is refused even with everything else a release needs.
    for key, value in {
        "WAREHOUSE_ENV": "development",
        "METRICS_TOKEN": "c" * 40,
        "WAREHOUSE_STAGE": "production",
    }.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError, match="WAREHOUSE_ENV"):
        production_settings()
    for key, value in {
        "WAREHOUSE_ENV": "production",
        "JWT_SECRET": "a" * 40,
        "JWT_REFRESH_SECRET": "b" * 40,
        "WAREHOUSE_DATABASE": "/var/lib/warehouse/warehouse.duckdb",
        "WAREHOUSE_MEMORY_LIMIT": "8GB",
        "WAREHOUSE_LOCAL_DIR": "/var/lib/warehouse",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("WAREHOUSE_STAGE")
    with pytest.raises(RuntimeError, match="WAREHOUSE_STAGE"):
        production_settings()
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    # Neither PostgreSQL nor a shared Redis is required.
    settings = production_settings()
    assert (settings.database_url, settings.rate_limit_url) == ("", "")
    # Without PostgreSQL the access logs need a directory that does not move with the release.
    monkeypatch.delenv("WAREHOUSE_LOCAL_DIR")
    with pytest.raises(ValueError, match="WAREHOUSE_LOCAL_DIR"):
        production_settings()
    # A database URL that is set is pinned to one port.
    monkeypatch.setenv("DATABASE_URL", "postgresql://database.example.test/warehouse")
    assert production_settings().database_url == "postgresql://database.example.test:5432/warehouse"
    monkeypatch.delenv("METRICS_TOKEN")
    with pytest.raises(RuntimeError, match="METRICS_TOKEN"):
        production_settings()


def test_staging_checks_refuse_live_host_or_plaintext(monkeypatch):
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    with pytest.raises(RuntimeError, match="staging"):
        staging_url()
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "http://staging.example.test")
    with pytest.raises(RuntimeError, match="HTTPS"):
        staging_url()
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://staging.example.test/prefix/")
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    assert staging_url() == "https://staging.example.test/prefix"
    monkeypatch.setenv("STAGING_BASE_URL", "https://wrong.example.test/prefix")
    with pytest.raises(RuntimeError, match="match"):
        staging_url()


def test_release_rejects_self_consistent_bundle_with_wrong_external_digest(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    files = ["verified_warehouse-0.1-py3-none-any.whl", "requirements.txt", "requirements-mcp.txt"]
    for file in files:
        (tmp_path / file).write_bytes(b"example")
    manifest = "".join(f"{sha256(b'example').hexdigest()}  {name}\n" for name in files)
    (tmp_path / "SHA256SUMS").write_text(manifest)
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path, "0" * 64)
    installer.assert_not_called()


def test_rollback_refuses_stage_mismatch_before_switch(tmp_path, monkeypatch, staging_host):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(new)
    verify = Mock()
    monkeypatch.setattr(release, "verify", verify)
    restart = Mock()
    monkeypatch.setattr(release, "restart", restart)
    with pytest.raises(ValueError, match="Host stage"):
        release.activate(tmp_path, old, "production", lambda: None)
    verify.assert_not_called()
    (old / "warehouse-release.sha256").unlink()
    with pytest.raises(ValueError, match="managed"):
        release.activate(tmp_path, old, "staging", lambda: None)
    verify.assert_not_called()
    restart.assert_not_called()
    assert current.resolve() == new


def test_bundle_without_the_mcp_requirements_never_installs(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    files = ["verified_warehouse-0.1-py3-none-any.whl", "requirements.txt"]
    for file in files:
        (tmp_path / file).write_bytes(b"example")
    (tmp_path / "SHA256SUMS").write_text(
        "".join(f"{sha256(b'example').hexdigest()}  {name}\n" for name in files)
    )
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path)
    installer.assert_not_called()


@pytest.fixture
def mcp_host(tmp_path, monkeypatch):
    """Write the host file of one agent's worker."""
    monkeypatch.setattr(release, "CONFIG", tmp_path)

    def write(agent: str, *lines: str, name: str | None = None) -> None:
        content = ["WAREHOUSE_STAGE=staging", f"MCP_AGENT={agent}", "MCP_AGENT_KEY=key", *lines]
        (tmp_path / f"mcp-{name or agent}.env").write_text("\n".join(content) + "\n")

    return write


@pytest.mark.parametrize("healthy", [True, False])
def test_mcp_activation_checks_stage_and_restores_last_release(tmp_path, monkeypatch, mcp_host, healthy):
    mcp_host(Agent.ANALYST, "MCP_PORT=8123")
    assert release.mcp_health_url(Agent.ANALYST) == "http://127.0.0.1:8123/health"
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    started = []

    def start(installed, agent):
        assert installed == current.resolve() and agent == Agent.ANALYST
        started.append(installed)
        if not healthy and installed == new:
            raise RuntimeError("MCP worker failed its health check")

    monkeypatch.setattr(release, "restart_mcp", start)
    with pytest.raises(ValueError, match="Host stage"):
        release.activate_mcp(tmp_path, new, "production", Agent.ANALYST)
    assert started == [] and current.resolve() == old
    if healthy:
        release.activate_mcp(tmp_path, new, "staging", Agent.ANALYST)
        assert started == [new]
        assert current.resolve() == new and (tmp_path / "previous").resolve() == old
    else:
        with pytest.raises(RuntimeError, match="health"):
            release.activate_mcp(tmp_path, new, "staging", Agent.ANALYST)
        assert started == [new, old] and current.resolve() == old


def test_mcp_worker_restart_checks_its_own_unit_and_port(tmp_path, monkeypatch, mcp_host, systemctl):
    mcp_host(Agent.SALES_BUILDER, "MCP_HOST=127.0.0.2", "MCP_PORT=8101")
    opened = []

    class Healthy:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    opener = SimpleNamespace(open=lambda url, timeout: opened.append(url) or Healthy())
    monkeypatch.setattr(release.urllib.request, "build_opener", lambda *_: opener)
    release.restart_mcp(tmp_path, Agent.SALES_BUILDER)
    unit_name = "warehouse-mcp@SALES_BUILDER.service"
    assert opened == ["http://127.0.0.2:8101/health"]
    assert systemctl.commands == [
        ("systemctl", "reset-failed", unit_name),
        ("systemctl", "restart", unit_name),
        ("systemctl", "is-active", "--quiet", unit_name),
    ]


def test_mcp_host_file_names_its_agent_and_a_port_of_its_own(mcp_host):
    mcp_host(Agent.ANALYST, "MCP_PORT=8101", name="SALES_BUILDER")
    with pytest.raises(ValueError, match="MCP_AGENT=SALES_BUILDER"):
        release.require_mcp("staging", Agent.SALES_BUILDER)
    mcp_host(Agent.SALES_BUILDER)
    mcp_host(Agent.ANALYST)
    # Two workers on the default port: the health check of one would reach the other.
    with pytest.raises(ValueError, match="MCP_PORT 8100"):
        release.require_mcp("staging", Agent.ANALYST)
    mcp_host(Agent.ANALYST, "MCP_PORT=8101")
    release.require_mcp("staging", Agent.ANALYST)
    release.require_mcp("staging", Agent.SALES_BUILDER)


def test_mcp_action_installs_and_activates_the_worker_of_its_agent(tmp_path, monkeypatch, mcp_host, capsys):
    mcp_host(Agent.REPORTING_BUILDER)
    root = tmp_path / "mcp-releases"
    root.mkdir()
    install = Mock(return_value=root / "REPORTING_BUILDER" / "new")
    activate = Mock()
    monkeypatch.setattr(release, "MCP_ROOT", root)
    monkeypatch.setattr(release, "install", install)
    monkeypatch.setattr(release, "activate_mcp", activate)
    arguments = ["mcp", str(tmp_path), "--digest", "a" * 64, "--stage", "staging"]
    command_line(monkeypatch, *arguments)
    with pytest.raises(SystemExit):
        release.main()
    assert "--agent" in capsys.readouterr().err
    command_line(monkeypatch, *arguments, "--agent", Agent.RELEASE_COORDINATOR)
    with pytest.raises(SystemExit):
        release.main()
    install.assert_not_called()

    command_line(monkeypatch, *arguments, "--agent", Agent.REPORTING_BUILDER)
    release.main()
    worker_root = root / "REPORTING_BUILDER"
    assert worker_root.stat().st_mode & 0o777 == 0o755  # the service account must read it
    install.assert_called_once_with(tmp_path, worker_root, "a" * 64, mcp=True)
    activate.assert_called_once_with(worker_root, install.return_value, "staging", "REPORTING_BUILDER")


@pytest.mark.asyncio
@pytest.mark.parametrize("quota_store", ["", "redis://quotas.example.test/0"], ids=["local", "shared"])
async def test_preflight_boots_the_release_without_its_warehouse_or_state_directory(
    monkeypatch, tmp_path, quota_store
):
    state = tmp_path / "state"
    settings = Settings(
        environment="production",
        jwt_secret="a" * 48,
        refresh_secret="b" * 48,
        metrics_token="m" * 48,
        local_directory=state,
        warehouse_database=str(state / "warehouse.duckdb"),
        warehouse_memory_limit="1GB",
        rate_limit_url=quota_store,
    )
    quotas = AsyncMock()
    monkeypatch.setattr("scripts.check_quotas.verify_quotas", quotas)
    built = []

    def recording(value, **options):
        built.append(options)
        return create_app(value, **options)

    monkeypatch.setattr(verify_release, "create_app", recording)
    await verify_release.preflight(settings)
    assert quotas.await_count == bool(quota_store)
    assert built == [{"open_warehouse": False}]
    # The release operator runs preflight: it creates nothing where the service keeps its files.
    assert not state.exists()
    # Development serves the API schema, which a release must not.
    with pytest.raises(RuntimeError, match="schema"):
        await verify_release.preflight(replace(settings, environment="development"))

    def unready(value, **options):
        app = create_app(value, **options)
        app.state.logs.ready = AsyncMock(return_value=False)
        return app

    monkeypatch.setattr(verify_release, "create_app", unready)
    with pytest.raises(RuntimeError, match="Expected 200, received 503"):
        await verify_release.preflight(settings)
    assert quotas.await_count == bool(quota_store)


def test_running_service_must_be_active_after_check(tmp_path, monkeypatch):
    run = Mock()
    verify = Mock()
    monkeypatch.setattr(release, "run", run)
    monkeypatch.setattr(release, "verify", verify)
    release.restart(tmp_path, "production", 90)
    verify.assert_called_once_with(tmp_path, "production", "running", 90)
    assert [call.args for call in run.call_args_list] == [
        ("systemctl", "reset-failed", "warehouse.service"),
        ("systemctl", "restart", "warehouse.service"),
        ("systemctl", "is-active", "--quiet", "warehouse.service"),
    ]


def test_unit_that_was_never_loaded_can_still_be_restarted(monkeypatch):
    def run(*args):
        if args[1] == "reset-failed":
            raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(release, "run", run)
    monkeypatch.setattr(release, "verify", Mock())
    release.restart(Path("/nowhere"), "production")


@pytest.mark.asyncio
async def test_ready_exposes_boot_identity_only_to_authorized_checks(monkeypatch, tmp_path):
    settings = Settings(metrics_token="m" * 40, local_directory=tmp_path)
    monkeypatch.setattr(production, "production_settings", lambda: settings)
    monkeypatch.setattr(production, "installed_digest", lambda: "a" * 64)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    app = production.production_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client,
    ):
        for token in ("", "wrong"):
            response = await client.get("/ready", headers=verify_release.bearer(token))
            assert response.status_code == 200
            assert (
                "x-warehouse-stage" not in response.headers and "x-warehouse-release" not in response.headers
            )
        await verify_release.verify_identity(client, settings)
        monkeypatch.setenv("WAREHOUSE_STAGE", "production")
        with pytest.raises(RuntimeError, match="digest"):
            await verify_release.verify_identity(client, settings)
        monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
        monkeypatch.setattr(verify_release, "installed_digest", lambda: "b" * 64)
        with pytest.raises(RuntimeError, match="digest"):
            await verify_release.verify_identity(client, settings)


def staging_ingress(monkeypatch, handler) -> Settings:
    """A staging release behind https://ingress.example.test/app, answered by `handler`."""
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test/app")
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    client = httpx.AsyncClient
    monkeypatch.setattr(
        verify_release.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    return Settings(metrics_token="m" * 40)


def fake_clock(monkeypatch) -> list[float]:
    """Let the checks wait without waiting: each sleep moves their clock on."""
    now = [0.0]

    async def sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(verify_release, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(verify_release, "asyncio", SimpleNamespace(sleep=sleep, run=asyncio.run))
    return now


RELEASE_HEADERS = {"X-Warehouse-Stage": "staging", "X-Warehouse-Release": "a" * 64}


@pytest.mark.asyncio
async def test_missing_identity_stops_staging_before_credentials_or_writes(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"status": "ready"})

    settings = staging_ingress(monkeypatch, handler)
    with pytest.raises(RuntimeError, match="digest"):
        await verify_release.staging(settings, "admin-token")
    assert [(r.method, r.url.path) for r in requests] == [("GET", "/app/ready")]
    assert requests[0].headers["authorization"] == f"Bearer {settings.metrics_token}"


class Warehouse:
    """A staging API: the run it accepts goes through `statuses`, and another one is busy `busy` times."""

    def __init__(self, *statuses: str, anonymous: int = 401, busy: int = 0, error_code: str | None = None):
        self.statuses = list(statuses)
        self.anonymous = anonymous
        self.busy = busy
        self.error_code = error_code
        self.urn = str(uuid4())
        self.requests = []

    def run(self, status_code: int) -> httpx.Response:
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        run = RunResponseDTO(
            urn=self.urn,
            kind="RELEASE",
            status=status,
            products=[],
            force=False,
            error_code=self.error_code,
            attempts=1,
            created_at=datetime.now(UTC),
        )
        return httpx.Response(status_code, json={"status": "SUCCESS", "data": run.model_dump(mode="json")})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, token = request.url.path, request.headers.get("authorization")
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, path, token, body))
        if path == "/app/ready":
            return httpx.Response(200, headers=RELEASE_HEADERS)
        if path == "/app/health":
            return httpx.Response(200)
        if token is None:
            return httpx.Response(self.anonymous)
        if path == f"/app{APIDefinition.RELEASE_FETCH.url}":
            release_ = ReleaseFetchResponseDTO(
                id="f" * 32, sequence=1, published_at=datetime.now(UTC), artifacts={}
            )
            return httpx.Response(200, json={"status": "SUCCESS", "data": release_.model_dump(mode="json")})
        if path == f"/app{APIPath.RUN_CREATE.url}":
            if self.busy:
                self.busy -= 1
                return httpx.Response(409, json={"status": "FAILED", "data": None})
            return self.run(202)
        assert path == f"/app{APIPath.RUN_FETCH.url.format(urn=self.urn)}"
        assert request.url.params["wait_seconds"] == "25"
        return self.run(200)


@pytest.mark.asyncio
async def test_staging_smoke_reads_the_release_and_follows_one_unforced_run(monkeypatch):
    fake_clock(monkeypatch)
    warehouse = Warehouse("RUNNING", "RUNNING", "PUBLISHED")
    settings = staging_ingress(monkeypatch, warehouse)
    await verify_release.staging(settings, "admin-token")

    probe, admin = f"Bearer {settings.metrics_token}", "Bearer admin-token"
    read, create = f"/app{APIDefinition.RELEASE_FETCH.url}", f"/app{APIPath.RUN_CREATE.url}"
    fetch = f"/app{APIPath.RUN_FETCH.url.format(urn=warehouse.urn)}"
    # Only the identity check carries a credential before the release is known to be this one.
    assert [request[:3] for request in warehouse.requests] == [
        ("GET", "/app/ready", probe),
        ("GET", "/app/health", None),
        ("GET", read, None),
        ("POST", create, None),
        ("GET", read, admin),
        ("POST", create, admin),
        ("GET", fetch, admin),
        ("GET", fetch, admin),
    ]
    body = warehouse.requests[5][3]
    assert body == {"request_urn": str(UUID(body["request_urn"])), "products": [], "force": False}


@pytest.mark.asyncio
async def test_staging_smoke_waits_for_another_run_and_accepts_nothing_to_build(monkeypatch):
    now = fake_clock(monkeypatch)
    warehouse = Warehouse("UNCHANGED", busy=2)
    settings = staging_ingress(monkeypatch, warehouse)
    await verify_release.staging(settings, "admin-token")
    assert now[0] == 30  # two refusals, spaced to stay under the rate limit of the run operation
    creates = [r for r in warehouse.requests if r[0] == "POST" and r[2]]
    assert len(creates) == 3 and len({body["request_urn"] for *_, body in creates}) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "warehouse, message",
    [
        (Warehouse("RUNNING", "FAILED", error_code="CONTRACT_FAILED"), "FAILED with CONTRACT_FAILED"),
        (Warehouse("RUNNING"), "did not end in time"),
        (Warehouse("PUBLISHED", busy=100), "Expected 202, received 409"),
        (Warehouse("PUBLISHED", anonymous=200), "Expected 401, received 200"),
    ],
    ids=["failed-run", "endless-run", "busy-past-the-window", "open-api"],
)
async def test_staging_smoke_fails(monkeypatch, warehouse, message):
    fake_clock(monkeypatch)
    settings = staging_ingress(monkeypatch, warehouse)
    with pytest.raises(RuntimeError, match=message):
        await verify_release.staging(settings, "admin-token", 60)


@pytest.mark.asyncio
async def test_running_checks_loopback_and_prefixed_ingress_without_proxy_or_redirects(monkeypatch):
    requests = []
    settings = Settings(metrics_token="m" * 40)
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test/api")
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "d" * 64)

    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(
            200,
            headers={"X-Warehouse-Stage": "production", "X-Warehouse-Release": "d" * 64},
        )

    client = httpx.AsyncClient

    def local_client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(verify_release.httpx, "AsyncClient", local_client)
    await verify_release.running(settings)
    assert requests == ["http://127.0.0.1:8000/ready", "https://ingress.example.test/api/ready"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "window, ready_after, passes",
    [(60, 30, True), (60, 90, False), (600, 500, True)],
    ids=["ready-in-time", "too-late", "longer-window"],
)
async def test_running_check_waits_for_readiness_within_the_activation_window(
    monkeypatch, window, ready_after, passes
):
    now = fake_clock(monkeypatch)

    def handler(request):
        if now[0] < ready_after:
            return httpx.Response(503)  # the coordinator builds its first release
        return httpx.Response(200, headers=RELEASE_HEADERS)

    settings = staging_ingress(monkeypatch, handler)
    if passes:
        await verify_release.running(settings, window)
        assert now[0] == ready_after
    else:
        with pytest.raises(RuntimeError, match="failed loopback or ingress"):
            await verify_release.running(settings, window)
        assert now[0] == window


def verify_command(monkeypatch, *arguments: str) -> SimpleNamespace:
    """Run scripts.verify_release on a managed staging host and record the check it made."""
    settings = Settings(metrics_token="m" * 40)
    checks = SimpleNamespace(running=AsyncMock(), staging=AsyncMock(), settings=settings)
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test")
    monkeypatch.setattr(verify_release, "production_settings", lambda: checks.settings)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    monkeypatch.setattr(verify_release, "running", checks.running)
    monkeypatch.setattr(verify_release, "staging", checks.staging)
    monkeypatch.setattr(sys, "argv", ["verify_release.py", *arguments])
    asyncio.run(verify_release.main())
    return checks


def test_verify_passes_the_token_and_the_activation_window_to_its_checks(tmp_path, monkeypatch):
    smoke = tmp_path / "smoke.env"
    smoke.write_text("STAGING_ADMIN_TOKEN=admin-token\n")
    checks = verify_command(monkeypatch, "smoke", "--staging-file", str(smoke), "--activation-seconds", "90")
    checks.staging.assert_awaited_once_with(checks.settings, "admin-token", 90)
    assert "STAGING_ADMIN_TOKEN" not in os.environ
    checks = verify_command(monkeypatch, "running")
    checks.running.assert_awaited_once_with(checks.settings, 60)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("smoke",), "STAGING_ADMIN_TOKEN"),
        (("smoke", "--staging-file", "EMPTY"), "STAGING_ADMIN_TOKEN"),
        (("running", "--activation-seconds", "0"), "at least 1"),
    ],
    ids=["no-staging-file", "no-token", "no-window"],
)
def test_verify_refuses_to_check_without_its_inputs(tmp_path, monkeypatch, capsys, arguments, message):
    (tmp_path / "smoke.env").write_text("STAGING_BASE_URL=https://ingress.example.test\n")
    arguments = [str(tmp_path / "smoke.env") if value == "EMPTY" else value for value in arguments]
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    with pytest.raises(SystemExit) as stopped:
        verify_command(monkeypatch, *arguments)
    assert stopped.value.code == 2
    assert message in capsys.readouterr().err


def workflow(name: str) -> dict:
    data = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())
    data["on"] = data.get("on", data.get(True))  # YAML 1.1 reads a bare "on" as true
    return data


def test_ci_installs_the_tpch_extension_and_requires_it():
    verify = workflow("checks.yml")["jobs"]["verify"]
    assert verify["env"]["WAREHOUSE_TEST_REQUIRE_TPCH"] == "1"
    commands = [step.get("run", "") for step in verify["steps"]]
    install = next(index for index, command in enumerate(commands) if "INSTALL tpch" in command)
    assert install < next(index for index, command in enumerate(commands) if "-m pytest" in command)
    assert not any("pg_dump" in command or "postgresql-client" in command for command in commands)


def test_release_workflow_passes_the_agent_and_the_activation_window():
    release_workflow = workflow("release.yml")
    inputs = release_workflow["on"]["workflow_dispatch"]["inputs"]
    assert tuple(inputs["agent"]["options"]) == release.MCP_AGENTS
    jobs = release_workflow["jobs"]
    for job in ("staging", "production", "rollback", "mcp"):
        (step,) = [s for s in jobs[job]["steps"] if "deploy/release.py" in s.get("run", "")]
        if job == "mcp":
            assert '--agent "$AGENT"' in step["run"] and step["env"]["AGENT"] == "${{ inputs.agent }}"
        else:
            assert '--activation-seconds "$ACTIVATION_SECONDS"' in step["run"]
            assert step["env"]["ACTIVATION_SECONDS"] == "${{ inputs.activation_seconds }}"


def test_documented_runtime_settings_start_a_release_in_the_state_directory(monkeypatch):
    runbook = (ROOT / "docs" / "release.md").read_text()
    example = re.search(r"```dotenv\n(.*?)```", runbook, re.DOTALL)[1]
    settings = dotenv_values(stream=StringIO(example), interpolate=False)
    for number, secret in enumerate(("JWT_SECRET", "JWT_REFRESH_SECRET", "METRICS_TOKEN")):
        settings[secret] = str(number) * 48  # the example leaves the secrets to the operator
    for name in ("DATABASE_URL", "REDIS_URL", "RATE_LIMIT_REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    state = Path("/var/lib") / unit("warehouse.service")["Service"]["StateDirectory"][0]
    started = production_settings()
    assert started.local_directory == state
    assert Path(started.warehouse_database).parent == state
    assert started.warehouse_backup_directory.parent == state


# Runs one entry module as a program, with no server, then reports which .env files it loaded.
PROBE = """
import os, runpy, sys
import uvicorn

uvicorn.run = uvicorn.Server.run = lambda *args, **kwargs: None
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except (Exception, SystemExit):
    pass  # Each one stops for want of a database, which this test does not give it.
print("loaded:", os.environ.get("FROM_PARENT", "-"), os.environ.get("FROM_CURRENT", "-"))
"""


@pytest.mark.parametrize("current", [True, False], ids=["own-env-file", "no-env-file"])
@pytest.mark.parametrize(
    "entry", ["main", "migrations.__main__", "scripts.prune_logs", "scripts.provision_blacklist"]
)
def test_entry_points_never_load_a_parent_directory_env_file(tmp_path, entry, current):
    # A copy, so that a search starting beside the file would find the planted parent file. It is copied
    # from the importable module: CI also runs the tests against the installed wheel, with no sources
    # beside them.
    program = tmp_path / "project" / "entry.py"
    working = program.parent / "work"
    working.mkdir(parents=True)
    program.write_text(Path(find_spec(entry).origin).read_text())
    (program.parent / "probe.py").write_text(PROBE)
    (tmp_path / ".env").write_text("FROM_PARENT=parent\n")
    if current:
        (working / ".env").write_text("FROM_CURRENT=current\n")

    result = subprocess.run(
        [sys.executable, str(program.parent / "probe.py"), str(program)],
        cwd=working,
        env={"HOME": str(tmp_path), "PATH": os.defpath, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert result.stdout.splitlines()[-1] == f"loaded: - {'current' if current else '-'}"
