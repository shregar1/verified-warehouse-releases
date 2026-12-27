"""Install immutable release bundles and switch a single systemd host atomically."""

import argparse
import fcntl
import os
import re
import signal
import subprocess
import time
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path("/srv/warehouse")
MCP_ROOT = Path("/srv/warehouse-mcp")
CONFIG = Path("/etc/warehouse")
UNIT = "warehouse.service"
# Runs `scripts.init --check` of one installed release as the service account.
CHECK_UNIT = "warehouse-check@{}.service"
MCP_UNIT = "warehouse-mcp@{}.service"
# Each agent has its own MCP worker. The agents left out run only inside the coordinator.
MCP_AGENTS = (
    "SHARED_MODELS_BUILDER",
    "SALES_BUILDER",
    "FULFILLMENT_BUILDER",
    "REPORTING_BUILDER",
    "ANALYST",
)


def run(*args: str | Path) -> None:
    subprocess.run(args, check=True)


def require_host(stage: str, settings: str = "runtime.env") -> None:
    # Check the operator-owned file in this controller before invoking any
    # previous installation, whose own deployment code can be older.
    lines = (CONFIG / settings).read_text(encoding="utf-8").splitlines()
    declarations = [line.strip() for line in lines if re.match(r"\s*(?:export\s+)?WAREHOUSE_STAGE\b", line)]
    if stage not in ("production", "staging") or declarations != [f"WAREHOUSE_STAGE={stage}"]:
        raise ValueError("Host stage does not match the selected deployment")


def database_configured() -> bool:
    """Whether runtime.env gives a PostgreSQL URL. Without one the access logs stay on the host."""
    value = ""
    for line in (CONFIG / "runtime.env").read_text(encoding="utf-8").splitlines():
        if declared := re.match(r"\s*(?:export\s+)?DATABASE_URL\s*=\s*(.*)", line):
            value = declared[1]
    # Empty quotes or a comment give no URL.
    return not re.fullmatch(r"""(?:""|'')?\s*(?:#.*)?""", value)


def require_managed(root: Path, candidate: Path) -> None:
    marker = candidate / "warehouse-release.sha256"
    if (
        candidate.parent != root
        or candidate.is_symlink()
        or not (candidate / "bin/python").is_file()
        or marker.is_symlink()
        or not marker.is_file()
        or not re.fullmatch("[a-f0-9]{64}", marker.read_text(encoding="ascii").strip())
    ):
        raise ValueError("Use a managed installation under the release root")


def install(bundle: Path, root: Path, digest: str | None = None, *, mcp: bool = False) -> Path:
    (wheel,) = bundle.glob("verified_warehouse-*.whl")
    locked = [bundle / "requirements.txt", bundle / "requirements-mcp.txt"]
    if not all(f.is_file() for f in locked):
        raise ValueError("Artifact checksum mismatch")
    requirements = locked[mcp]
    manifest = "".join(f"{sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (wheel, *locked))
    actual = sha256(manifest.encode()).hexdigest()
    if manifest != (bundle / "SHA256SUMS").read_text() or (digest is not None and actual != digest):
        raise ValueError("Artifact checksum mismatch")
    dest = Path(mkdtemp(prefix=actual[:16] + "-", dir=root))
    dest.chmod(0o755)
    python = dest / "bin/python"
    run("uv", "venv", "--no-managed-python", "--python", "3.13", dest)
    run(
        "uv",
        "pip",
        "install",
        "--python",
        python,
        "--require-hashes",
        "--only-binary",
        ":all:",
        "--no-deps",
        "-r",
        requirements,
    )
    run("uv", "pip", "install", "--python", python, "--no-deps", wheel)
    run("uv", "pip", "check", "--python", python)
    marker = dest / "warehouse-release.sha256"
    marker.write_text(actual + "\n", encoding="ascii")
    marker.chmod(0o444)
    if mcp:
        run(python, "-I", "-c", "import mcp_server.__main__")
    else:
        run(python, "-I", "-m", "scripts.simulation", "--strict")
    return dest


def switch(link: Path, target: Path) -> None:
    temp = link.with_name(f".{link.name}.{os.getpid()}")
    temp.symlink_to(target, target_is_directory=True)
    os.replace(temp, link)


def verify(candidate: Path, stage: str, mode: str, activation_seconds: int | None = None) -> None:
    options = ["--env-file", CONFIG / "runtime.env", "--stage", stage]
    if mode == "smoke":
        options.extend(["--staging-file", CONFIG / "smoke.env"])
    if activation_seconds:
        options.extend(["--activation-seconds", str(activation_seconds)])
    run(candidate / "bin/python", "-I", "-m", "scripts.verify_release", mode, *options)


def reset_failed(unit: str) -> None:
    # A unit that failed repeatedly is refused by its start limit until this clears the count. A unit
    # that has not been loaded yet is refused here, and needs no clearing.
    with suppress(subprocess.CalledProcessError):
        run("systemctl", "reset-failed", unit)


def start_current() -> None:
    """Start the service again after a stop that led to no switch."""
    reset_failed(UNIT)
    # A current release that does not start either must not hide why the service was stopped.
    with suppress(subprocess.CalledProcessError):
        run("systemctl", "start", UNIT)


@contextmanager
def termination_interrupts() -> Iterator[None]:
    """Let SIGTERM raise KeyboardInterrupt here, as SIGINT does, so that the cleanup of the block runs."""
    previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


# The service is stopped in here, so a controller that is told to end must start it again first.
@termination_interrupts()
def require_catalog(build: Path) -> None:
    """Stop the service and let `build` check the warehouse catalog as the service account, because an
    open database admits no other process. A build that cannot open it is not started: the release that
    `current` points at is, as it also is when this is interrupted or terminated."""
    check = CHECK_UNIT.format(build.name)
    refusal = None
    try:
        run("systemctl", "stop", UNIT)
        try:
            run("systemctl", "start", check)
        except subprocess.CalledProcessError as error:
            refusal = error
    except BaseException:
        # Interrupted, cancelled or not able to stop. systemd goes on with a check that was started,
        # and that holds the database until it is stopped.
        with suppress(subprocess.CalledProcessError):
            run("systemctl", "stop", check)
        start_current()
        raise
    if refusal is not None:
        start_current()
        raise RuntimeError(
            f"{build} cannot open the warehouse catalog and was not started. Read journalctl -u {check}. "
            "If a later release upgraded the catalog, stop warehouse.service, restore the backup taken "
            "before that upgrade and run the rollback again. Check that warehouse.service is running."
        ) from refusal


def restart(candidate: Path, stage: str, activation_seconds: int | None = None) -> None:
    reset_failed(UNIT)
    run("systemctl", "restart", UNIT)
    verify(candidate, stage, "running", activation_seconds)
    run("systemctl", "is-active", "--quiet", UNIT)


def activate(
    root: Path,
    candidate: Path,
    stage: str,
    check: Callable[[], None],
    activation_seconds: int | None = None,
    *,
    rollback: bool = False,
) -> None:
    require_host(stage)
    current = root / "current"
    prior = current.resolve(strict=True) if current.is_symlink() else None
    require_managed(root, candidate)
    if prior:
        require_managed(root, prior)
    # Recheck immediately before switching, including on explicit rollback.
    verify(candidate, stage, "config")
    if rollback:
        require_catalog(candidate)
    switch_over(
        root,
        candidate,
        prior,
        lambda installed: restart(installed, stage, activation_seconds),
        UNIT,
        check,
        # The new release may have upgraded the catalog. Then the previous one is not started again.
        require_restorable=require_catalog,
    )


def switch_over(
    root: Path,
    candidate: Path,
    prior: Path | None,
    start: Callable[[Path], None],
    unit: str,
    check: Callable[[], None] = lambda: None,
    require_restorable: Callable[[Path], None] = lambda _: None,
) -> None:
    current = root / "current"
    switch(current, candidate)
    try:
        start(candidate)
        check()
        if prior:
            switch(root / "previous", prior)
    except BaseException:
        if prior:
            try:
                require_restorable(prior)
            except BaseException:
                switch(root / "previous", prior)  # where a rollback goes once that is repaired
                raise
            switch(current, prior)
            start(prior)
        else:
            current.unlink()
            run("systemctl", "stop", unit)
        raise


def mcp_environment(agent: str) -> Path:
    return CONFIG / f"mcp-{agent}.env"


def mcp_address(environment: Path) -> tuple[str, str]:
    values = {"MCP_HOST": "127.0.0.1", "MCP_PORT": "8100"}
    for line in environment.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and name in values and value:
            values[name] = value
    if not re.fullmatch(r"[A-Za-z0-9.-]+", values["MCP_HOST"]) or not values["MCP_PORT"].isdecimal():
        raise ValueError(f"Use a plain MCP_HOST and MCP_PORT in {environment.name}")
    return values["MCP_HOST"], values["MCP_PORT"]


def require_mcp(stage: str, agent: str) -> None:
    """The host file of the agent's worker names this stage, this agent and a port of its own."""
    environment = mcp_environment(agent)
    require_host(stage, environment.name)
    lines = environment.read_text(encoding="utf-8").splitlines()
    declarations = [line.strip() for line in lines if re.match(r"\s*(?:export\s+)?MCP_AGENT\b", line)]
    if declarations != [f"MCP_AGENT={agent}"]:
        raise ValueError(f"{environment.name} must set MCP_AGENT={agent}")
    # A second worker could not listen there, and the health check would reach the first one.
    port = mcp_address(environment)[1]
    for other in CONFIG.glob("mcp-*.env"):
        if other != environment and mcp_address(other)[1] == port:
            raise ValueError(f"{other.name} already uses MCP_PORT {port}")


def mcp_health_url(agent: str) -> str:
    host, port = mcp_address(mcp_environment(agent))
    return f"http://{host}:{port}/health"


def restart_mcp(_: Path, agent: str) -> None:
    unit = MCP_UNIT.format(agent)
    reset_failed(unit)
    run("systemctl", "restart", unit)
    # The worker's own listener, without any proxy from the operator's environment.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url = mcp_health_url(agent)
    deadline = time.monotonic() + 60
    while True:
        try:
            with opener.open(url, timeout=4) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("MCP worker failed its health check")
        time.sleep(1)
    run("systemctl", "is-active", "--quiet", unit)


def activate_mcp(root: Path, candidate: Path, stage: str, agent: str) -> None:
    require_mcp(stage, agent)
    current = root / "current"
    prior = current.resolve(strict=True) if current.is_symlink() else None
    require_managed(root, candidate)
    if prior:
        require_managed(root, prior)
    switch_over(
        root,
        candidate,
        prior,
        lambda installed: restart_mcp(installed, agent),
        MCP_UNIT.format(agent),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["install-test", "staging", "production", "rollback", "mcp", "rollback-mcp"]
    )
    parser.add_argument("bundle", type=Path, nargs="?")
    parser.add_argument("--test-root", type=Path)
    parser.add_argument(
        "--stage", choices=["staging", "production"], help="Required host stage for rollback and MCP actions"
    )
    parser.add_argument("--mcp", action="store_true", help="With install-test, install the MCP worker set")
    parser.add_argument("--agent", choices=MCP_AGENTS, help="Agent whose worker an MCP action changes")
    parser.add_argument("--digest", help="Expected SHA-256 of SHA256SUMS from the verified build")
    parser.add_argument(
        "--activation-seconds",
        type=int,
        help="How long an activation waits for the coordinator to be ready (default 60)",
    )
    args = parser.parse_args()
    if args.activation_seconds is not None and args.activation_seconds < 1:
        parser.error("--activation-seconds must be at least 1")
    if args.action == "install-test":
        if not args.test_root or not args.bundle:
            parser.error("Specify a bundle and --test-root")
        args.test_root.mkdir(parents=True, exist_ok=True)
        print(install(args.bundle, args.test_root.resolve(), args.digest, mcp=args.mcp))
        return
    if args.action in ("rollback", "mcp", "rollback-mcp") and not args.stage:
        parser.error("Rollback and MCP actions require --stage")
    if args.action in ("mcp", "rollback-mcp") and not args.agent:
        parser.error("MCP actions require --agent")
    if not args.action.startswith("rollback") and (not args.bundle or not args.digest):
        parser.error("Specify the verified release directory and --digest")
    if args.action in ("mcp", "rollback-mcp"):
        root = MCP_ROOT / args.agent
        with (MCP_ROOT / ".deploy.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            require_mcp(args.stage, args.agent)
            if args.action == "mcp":
                if not root.is_dir():
                    root.mkdir()
                    root.chmod(0o755)  # the service account reads the releases, whatever the umask
                candidate = install(args.bundle, root, args.digest, mcp=True)
            else:
                candidate = (root / "previous").resolve(strict=True)
            activate_mcp(root, candidate, args.stage, args.agent)
        return
    with (ROOT / ".deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require_host(args.stage if args.action == "rollback" else args.action)
        if args.action == "rollback":
            previous = (ROOT / "previous").resolve(strict=True)
            activate(ROOT, previous, args.stage, lambda: None, args.activation_seconds, rollback=True)
            return
        dest = install(args.bundle, ROOT, args.digest)
        verify(dest, args.action, "config")
        if database_configured():
            run(
                dest / "bin/python",
                "-I",
                "-m",
                "migrations",
                "--env-file",
                CONFIG / "migration.env",
                "--runtime-file",
                CONFIG / "runtime.env",
                "--stage",
                args.action,
            )
        verify(dest, args.action, "preflight")
        activate(
            ROOT,
            dest,
            args.action,
            lambda: (
                verify(dest, "staging", "smoke", args.activation_seconds)
                if args.action == "staging"
                else None
            ),
            args.activation_seconds,
        )


if __name__ == "__main__":
    main()
