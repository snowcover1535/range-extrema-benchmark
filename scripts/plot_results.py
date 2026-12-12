"""Summarize validated benchmark rows and produce the report figures."""

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from progress import log
from run_experiment import CROSSOVER_WINDOWS, INPUT_SEEDS, METHODS, REPEATS, SEED_WINDOWS, conditions

LABELS = {"scan": "Direct scan", "deque": "Monotonic deque", "block": "Block extrema"}
COLORS = {"scan": "#747887", "deque": "#737ead", "block": "#30395e"}
MARKERS = {"scan": "s", "deque": "^", "block": "o"}
GROUP = ("n", "w", "pattern", "seed", "method")
METRICS = ("scratch_bytes", "comparisons", "expired", "dominated", "q")


def summarize(source, profile):
    buckets = defaultdict(list)
    with source.open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["status"] != "ok":
                raise ValueError(f"incomplete measurement: {row}")
            key = (int(row["n"]), int(row["w"]), row["pattern"], int(row["seed"]), row["method"])
            buckets[key].append(row)
    expected_keys = {(*case, method) for case in conditions(profile) for method in METHODS}
    if set(buckets) != expected_keys:
        raise ValueError("measurement keys differ from the experiment configuration")
    expected_repeats = REPEATS[profile]
    results = []
    validations = defaultdict(set)
    for key, rows in sorted(buckets.items()):
        timed = {int(r["repeat"]): int(r["elapsed_ns"]) for r in rows if r["phase"] == "time"}
        times = list(timed.values())
        counts = [r for r in rows if r["phase"] == "count"]
        if (set(timed) != set(range(1, expected_repeats + 1)) or len(counts) != 1
                or sum(r["phase"] == "warmup" for r in rows) != 1 or len(rows) != expected_repeats + 2):
            raise ValueError(f"invalid phase coverage: {key}")
        signatures = {(int(row["q"]), row["input_checksum"], row["output_checksum"]) for row in rows}
        validations[key[:-1]].update(signatures)
        stats = {name: int(counts[0][name]) for name in METRICS}
        if stats["q"] != key[0] - key[1] + 1:
            raise ValueError(f"invalid output count: {key}")
        if key[-1] == "scan" and stats["comparisons"] != 2 * stats["q"] * (key[1] - 1):
            raise ValueError(f"direct scan count differs from theory: {key}")
        if key[-1] == "block":
            full_blocks, remainder = divmod(key[0], key[1])
            blocks = full_blocks + bool(remainder)
            prefix_pairs = key[0] - blocks
            suffix_pairs = (blocks - 1) * (key[1] - 1)
            crossing_windows = stats["q"] - full_blocks
            if stats["comparisons"] != 2 * (prefix_pairs + suffix_pairs + crossing_windows):
                raise ValueError(f"block comparison count differs from theory: {key}")
        group = dict(zip(GROUP, key))
        if profile != "seeds":
            del group["seed"]
        results.append({**group, **stats, "repeats": len(times),
                        "median_ns": int(statistics.median(times)), "min_ns": min(times),
                        "max_ns": max(times)})
        if profile == "crossover":
            results[-1]["faster_than_deque"] = ""
            if key[-1] != "deque":
                deque_rows = buckets[(*key[:-1], "deque")]
                results[-1]["faster_than_deque"] = sum(
                    timed[int(r["repeat"])] < int(r["elapsed_ns"])
                    for r in deque_rows if r["phase"] == "time"
                )
    if any(len(signatures) != 1 for signatures in validations.values()):
        raise ValueError("output or input checksum differs across methods")
    return results


def select(rows, method, **match):
    return [r for r in rows if r["method"] == method and all(r[k] == v for k, v in match.items())]


def save(fig, output, name):
    fig.savefig(output / f"{name}.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def style_axis(ax, ylabel):
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.22)
    ax.set_axisbelow(True)


def timing_series(ax, rows, dimension, **match):
    for method in METHODS:
        series = sorted(select(rows, method, **match), key=lambda row: row[dimension])
        x = [r[dimension] for r in series]
        center = [r["median_ns"] / 1e6 for r in series]
        below = [(r["median_ns"] - r["min_ns"]) / 1e6 for r in series]
        above = [(r["max_ns"] - r["median_ns"]) / 1e6 for r in series]
        ax.errorbar(x, center, yerr=[below, above], marker=MARKERS[method], capsize=3,
                    color=COLORS[method], label=LABELS[method])
    ax.set(xscale="log", yscale="log")
    style_axis(ax, "Elapsed time (ms)")
    ax.legend(frameon=False)


def window_chart(rows, output):
    fig, ax = plt.subplots(figsize=(7.0, 3.4), layout="constrained")
    timing_series(ax, rows, "w", n=1_000_000, pattern="walk")
    ax.set_xlabel("Window length W (bars)")
    save(fig, output, "window")


def crossover_chart(rows, output):
    fig, ax = plt.subplots(figsize=(6.8, 3.6), layout="constrained")
    windows = [w for w in CROSSOVER_WINDOWS if 30 <= w <= 35]
    for method, color in (("scan", "#a24c28"), ("deque", "#30395e")):
        medians = {r["w"]: r["median_ns"] / 1e6 for r in select(rows, method)}
        ax.plot(windows, [medians[w] for w in windows], color=color,
                marker=MARKERS[method], linewidth=2, label=LABELS[method])
    ax.set_xticks(windows)
    ax.set_xlabel("Window length W (bars)")
    style_axis(ax, "Median time (ms)")
    fig.legend(frameon=False, ncols=2, loc="outside upper center")
    save(fig, output, "crossover")


def seed_chart(rows, output):
    times = {(r["w"], r["seed"], r["method"]): r["median_ns"] for r in rows}
    fig, ax = plt.subplots(figsize=(7.0, 3.8), layout="constrained")
    medians = []
    for w in SEED_WINDOWS:
        gaps = [(times[w, s, "scan"] - times[w, s, "deque"]) / 1e6 for s in INPUT_SEEDS]
        medians.append(statistics.median(gaps))
        offsets = [w + 0.045 * (s - statistics.mean(INPUT_SEEDS)) for s in INPUT_SEEDS]
        ax.scatter(offsets, gaps, color="#737ead", alpha=0.8, s=26,
                   label="Individual seed" if w == SEED_WINDOWS[0] else None)
    ax.axhline(0, color="#a24c28", linestyle="--", linewidth=1.3)
    ax.plot(SEED_WINDOWS, medians, color=COLORS["block"], marker="D", label="Median gap")
    ax.set_xticks(SEED_WINDOWS)
    ax.set_xlabel("Window length W (bars)")
    style_axis(ax, "Scan minus deque (ms)")
    fig.legend(frameon=False, ncols=2, loc="outside upper center")
    save(fig, output, "seed_gaps")


def grouped_bars(ax, rows, order, xkey, value, methods, **match):
    width = 0.24 if len(methods) == 3 else 0.32
    for i, method in enumerate(methods):
        indexed = {r[xkey]: r for r in select(rows, method, **match)}
        offsets = [j + (i - (len(methods) - 1) / 2) * width for j in range(len(order))]
        ax.bar(offsets, [value(indexed[key]) for key in order], width,
               color=COLORS[method], label=LABELS[method])
    ax.set_xticks(list(range(len(order))), [str(k) for k in order])


def pattern_chart(rows, output):
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 3.35), layout="constrained")
    order = ("walk", "flat", "shock")
    subset = {"n": 1_000_000, "w": 240}
    methods = ("deque", "block")
    grouped_bars(axes[0], rows, order, "pattern", lambda r: r["median_ns"] / 1e6,
                 methods, **subset)
    grouped_bars(axes[1], rows, order, "pattern", lambda r: r["comparisons"] / r["n"],
                 methods, **subset)
    style_axis(axes[0], "Median time (ms)")
    style_axis(axes[1], "Price comparisons per input bar")
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False)
    save(fig, output, "pattern")


def scale_chart(rows, output):
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 3.2), layout="constrained")
    timing_series(axes[0], rows, "n", w=240, pattern="walk")
    axes[0].set_xlabel("Input bars N")
    grouped_bars(axes[1], rows, (5, 20, 60, 240, 1000), "w",
                 lambda r: r["scratch_bytes"] / 1024, METHODS, n=1_000_000, pattern="walk")
    axes[1].set_xlabel("Window length W (bars)")
    style_axis(axes[1], "Auxiliary buffers (KiB)")
    save(fig, output, "scale_memory")


def smoke_chart(rows, output):
    fig, ax = plt.subplots(figsize=(5.0, 2.7), layout="constrained")
    ax.bar([LABELS[r["method"]] for r in rows], [r["median_ns"] / 1e3 for r in rows],
           color=[COLORS[r["method"]] for r in rows])
    style_axis(ax, "Median time (µs)")
    save(fig, output, "smoke")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=REPEATS)
    parser.add_argument("--results", required=True, type=Path)
    args = parser.parse_args()
    started = perf_counter()
    total = 1 if args.profile == "boundary" else 2
    log(0, total, "validating raw measurements", started)
    rows = summarize(args.results / "measurements.csv", args.profile)
    with (args.results / "summary.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    log(1, total, f"saved {len(rows)} summary rows", started)
    if args.profile == "boundary":
        return
    figure_start = perf_counter()
    if args.profile == "smoke":
        smoke_chart(rows, args.results)
    elif args.profile == "crossover":
        crossover_chart(rows, args.results)
    elif args.profile == "seeds":
        seed_chart(rows, args.results)
    else:
        window_chart(rows, args.results)
        pattern_chart(rows, args.results)
        scale_chart(rows, args.results)
    log(2, 2, "figures saved", figure_start)


if __name__ == "__main__":
    main()
