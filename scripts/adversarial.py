"""Run Alpha's test suite, recovery stress test and seeded API simulations.

Run python -m scripts.adversarial from the repository root.

Class:
    None.

Method:
    execute(log, *args, timeout, **env) (Any | int): Execute adversarial.
    simulate(folder, seed) (tuple): Run one deterministic simulation and verify the complete expected sequence.
    batch(folder) (bool): Run the simulation seeds concurrently and collect their coverage and results.
    main() (Any): Run the adversarial command using the supplied command-line options.

Var:
    SEEDS (Any): Named value for seeds.

Example:
    >>> from scripts.adversarial import execute
    >>> from inspect import signature
    >>> 'log' in signature(execute).parameters
    True
"""

import csv
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import mkdtemp
from time import monotonic

from scripts.simulation import IMPACT, refreshes

SEEDS = range(1, 101)


def execute(log, *args, timeout, **env):
    """Execute adversarial.

    Args:
        log (Callable): Callback for reporting progress.
        args (tuple): Additional positional arguments.
        timeout (int): Maximum wait for the operation.
        env (dict): Env.

    Returns:
        Any | int: Outcome of the adversarial operation.

    Raises:
        None.
    """
    with log.open("w") as output:
        try:
            return subprocess.run(
                [sys.executable, "-u", "-m", *args],
                env={**os.environ, **env},
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            ).returncode
        except subprocess.TimeoutExpired:
            print(f"TIMEOUT after {timeout}s", file=output)
            return 124


def simulate(folder, seed):
    """Run one deterministic simulation and verify the complete expected sequence.

    Args:
        folder (Path): Directory containing the operation’s files.
        seed (Any): Seed for a repeatable simulation.

    Returns:
        tuple: Simulate result.

    Raises:
        None.
    """
    start = monotonic()
    log = folder / f"{seed}.log"
    code = execute(log, "scripts.simulation", timeout=180, SIMULATION_SEED=str(seed))
    lines = log.read_text().splitlines()
    passed = sum(line.startswith("PASS ") for line in lines)
    generated = [line for line in lines if line.startswith("PASS generated ")]
    sequence = [tuple(targets) for name, targets in refreshes(str(seed)) if name.startswith("generated ")]
    expected = [f"PASS generated {i} {list(group)}: POST /refresh" for i, group in enumerate(sequence, 1)]
    ok = (
        code == 0 and passed == 102 and len(generated) == 20 and generated == expected
        and f"Replay with SIMULATION_SEED={seed} make simulation" in lines
        and "102 passed, 0 failed, 0 uncovered operations" in lines
    )
    row = (seed, code, passed, len(generated), round(monotonic() - start, 2), "PASS" if ok else "FAIL")
    return row, tuple(sequence) if ok else ()


def batch(folder):
    """Run the simulation seeds concurrently and collect their coverage and results.

    Args:
        folder (Path): Directory containing the operation’s files.

    Returns:
        bool: Whether the batch check succeeds.

    Raises:
        None.
    """
    failures = []
    sequences, subsets = set(), set()
    with (folder / "results.csv").open("w", newline="") as output, ThreadPoolExecutor(max_workers=4) as pool:
        writer = csv.writer(output)
        writer.writerow(["seed", "exit", "checks_passed", "generated", "seconds", "result"])
        jobs = [pool.submit(simulate, folder, seed) for seed in SEEDS]
        for count, job in enumerate(as_completed(jobs), 1):
            row, sequence = job.result()
            writer.writerow(row)
            output.flush()
            if not sequence:
                failures.append(row[0])
                print(f"FAIL seed {row[0]} — see {folder / f'{row[0]}.log'}", flush=True)
            else:
                sequences.add(sequence)
                subsets.update(map(frozenset, sequence))
            if count % 10 == 0:
                print(f"{count}/{len(SEEDS)} seeds complete, {len(failures)} failed", flush=True)
    print(f"{len(sequences)} distinct sequences, {len(subsets)} product subsets")
    if failures:
        print("Failed seeds:", sorted(failures))
    return not failures and len(sequences) == len(SEEDS) and len(subsets) == 2 ** len(IMPACT)


def main():
    """Run the adversarial command using the supplied command-line options.

    Args:
        None.

    Returns:
        Any: Main result.

    Raises:
        None.
    """
    root = Path(".demo")
    root.mkdir(exist_ok=True)
    folder = Path(mkdtemp(prefix="adversarial-", dir=root)).resolve()
    print(f"Results in {folder}", flush=True)
    passed = True
    for name, tests in [("suite", []), ("stress", ["scripts.stress"])]:
        log = folder / f"{name}.log"
        code = execute(log, "unittest", "-v", *tests, timeout=900 if name == "suite" else 180)
        print(f"{'FAIL' if code else 'PASS'} {name} — see {log}", flush=True)
        if code:
            passed = False
    passed = batch(folder) and passed
    print("PASS adversarial" if passed else "FAIL adversarial")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
