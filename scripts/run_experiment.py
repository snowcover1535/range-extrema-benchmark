"""Run the C++ benchmark with reproducible inputs and phase-specific records."""

import argparse
import csv
import json
import platform
import random
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from progress import log

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("scan", "deque", "block")
REPEATS = {"smoke": 2, "full": 5, "boundary": 7, "crossover": 11, "seeds": 11}
INPUT_SEEDS = tuple(range(1, 11))
SEED_WINDOWS = tuple(range(30, 37))
CROSSOVER_WINDOWS = (25, 30, 31, 32, 33, 34, 35, 40, 45, 50)
DATA_SEED = 42
ORDER_SEED = 1729
TIMEOUT = 120
COLUMNS = (
    "n", "w", "pattern", "seed", "method", "phase", "repeat", "status",
    "elapsed_ns", "scratch_bytes", "comparisons", "expired", "dominated",
    "q", "input_checksum", "output_checksum", "detail",
)


def baseline_conditions(profile):
    if profile == "smoke":
        return ((1_000, 20, "walk"),)
    if profile == "boundary":
        return ((1_000_000, 1_000_000, "walk"),)
    if profile == "crossover":
        return [(1_000_000, w, "walk") for w in CROSSOVER_WINDOWS]
    sizes = [(1_000_000, w, "walk") for w in (5, 20, 60, 240, 1_000)]
    patterns = [(1_000_000, 240, pattern) for pattern in ("flat", "shock")]
    scales = [(n, 240, "walk") for n in (100_000, 10_000_000)]
    return sizes + patterns + scales


def conditions(profile):
    if profile == "seeds":
        return [(1_000_000, w, "walk", seed) for seed in INPUT_SEEDS for w in SEED_WINDOWS]
    return [(*case, DATA_SEED) for case in baseline_conditions(profile)]


def run_once(binary, row):
    mode = "count" if row["phase"] == "count" else "time"
    cmd = [str(binary), row["method"], str(row["n"]), str(row["w"]),
           row["pattern"], str(row["seed"]), mode]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return {**row, "status": "timeout", "detail": f"subprocess exceeded {TIMEOUT}s"}
    if proc.returncode:
        status = "allocation_failure" if proc.returncode == 3 else "error"
        return {**row, "status": status, "detail": proc.stderr.strip() or str(proc.returncode)}
    result = json.loads(proc.stdout)
    if mode == "count":
        result.pop("elapsed_ns")
    return {**row, **result, "status": "ok"}


def describe_environment(binary, profile, repeats):
    cpu = platform.processor()
    memory = "unknown"
    if Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    if Path("/proc/meminfo").exists():
        memory = Path("/proc/meminfo").read_text().splitlines()[0].split(":", 1)[1].strip()
    build_compiler = subprocess.check_output(["g++", "--version"], text=True).splitlines()[0]
    return {
        "profile": profile,
        "platform": platform.platform(),
        "cpu_model": cpu,
        "memory_visible_to_os": memory,
        "compiler": build_compiler,
        "compile_flags": "-std=c++17 -O2 -Wall -Wextra -Wpedantic",
        "python": platform.python_version(),
        "worker_threads": 1,
        "data_seed": INPUT_SEEDS if profile == "seeds" else DATA_SEED,
        "order_seed": ORDER_SEED,
        "timeout_seconds": TIMEOUT,
        "warmups_per_method": 1,
        "timed_repeats_per_method": repeats,
        "count_repeats_per_method": 1,
        "binary": str(binary.relative_to(ROOT)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=REPEATS)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    started = perf_counter()
    args.output.mkdir(exist_ok=True, parents=True)
    binary = ROOT / "build" / "benchmark"
    repeats = REPEATS[args.profile]
    cases = conditions(args.profile)
    total = len(cases) * len(METHODS) * (repeats + 2)
    done = 0
    problems = 0
    rng = random.Random(ORDER_SEED)
    if args.profile == "seeds":
        rng.shuffle(cases)
    log(done, total, f"{args.profile} experiment starting", started)
    (args.output / "environment.json").write_text(
        json.dumps(describe_environment(binary, args.profile, repeats), indent=2) + "\n"
    )
    with (args.output / "measurements.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for n, w, pattern, seed in cases:
            reference = None
            phases = [("warmup", 1), *(("time", r) for r in range(1, repeats + 1)), ("count", 1)]
            for phase, repeat in phases:
                order = list(METHODS)
                rng.shuffle(order)
                for method in order:
                    stage_start = perf_counter()
                    row = run_once(binary, {"n": n, "w": w, "pattern": pattern,
                                            "seed": seed, "method": method,
                                            "phase": phase, "repeat": repeat})
                    if row["status"] == "ok":
                        key = (row["q"], row["input_checksum"], row["output_checksum"])
                        if reference is None:
                            reference = key
                        if key != reference:
                            row.update(status="mismatch", detail=f"expected {reference!r}, got {key!r}")
                    writer.writerow(row)
                    stream.flush()
                    done += 1
                    log(done, total, f"N={n} W={w} seed={seed} {pattern} {method} {phase}/{repeat} {row['status']}",
                        stage_start)
                    if row["status"] == "mismatch":
                        print(f"validation failed: {row['detail']}", file=sys.stderr)
                        return 3
                    problems += row["status"] != "ok"
    log(done, total, f"{args.profile} complete, {problems} failed rows", started)
    return 2 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
