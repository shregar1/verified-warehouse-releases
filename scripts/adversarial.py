"""Run Alpha's test suite, recovery stress test and seeded API simulations."""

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
