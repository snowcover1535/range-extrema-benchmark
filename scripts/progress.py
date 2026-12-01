"""Timestamped progress reporting outside timed benchmark regions."""

from datetime import datetime
from time import perf_counter
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")


def log(done, total, stage, started):
    now = datetime.now(KST).isoformat(timespec="seconds")
    elapsed = perf_counter() - started
    print(f"[{now}] {done}/{total} ({done / total:.0%}) {stage} | {elapsed:.2f}s", flush=True)
