"""CPU and memory used by each pipeline stage.

CPU comes from the process CPU clock (all threads). Peak memory is the largest resident set size
(RSS) seen by a sampling thread while the stage runs, so a spike shorter than the sampling
interval can be missed.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from typing import Any

import psutil

SAMPLE_INTERVAL_S = 0.05
# The OS CPU clock ticks every ~16 ms on Windows, so CPU usage of very short stages is noise.
MIN_SECONDS_FOR_CPU = 0.5


class ResourceSampler:
    """Measure the current process between ``start()`` and ``stop()``."""

    def __init__(self, interval: float = SAMPLE_INTERVAL_S) -> None:
        self._process = psutil.Process()
        self._interval = interval
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._peak = 0
        self._cpu_start = 0.0

    def _read_rss(self) -> None:
        self._peak = max(self._peak, self._process.memory_info().rss)

    def _sample(self) -> None:
        while not self._done.wait(self._interval):
            self._read_rss()

    def start(self) -> ResourceSampler:
        self._cpu_start = time.process_time()
        self._read_rss()
        self._thread.start()
        return self

    def stop(self) -> dict[str, float]:
        self._done.set()
        self._thread.join()
        self._read_rss()
        return {
            "cpu_seconds": round(time.process_time() - self._cpu_start, 3),
            "memory_peak_mb": round(self._peak / 2**20, 1),
        }


def aggregate_stages(runs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """One summary per stage name: total time and CPU, highest memory peak, failures.

    A stage that runs once per batch (e.g. ``drift_detection``) is summed over the batches.
    ``cpu_cores`` is the average number of busy cores, or None when the stage is too short.
    """
    totals: dict[str, dict[str, Any]] = {}
    for r in runs:
        t = totals.setdefault(
            r["stage"],
            {
                "stage": r["stage"],
                "runs": 0,
                "failed": 0,
                "duration_seconds": 0.0,
                "cpu_seconds": 0.0,
                "memory_peak_mb": 0.0,
            },
        )
        t["runs"] += 1
        t["failed"] += r["status"] == "failed"
        t["duration_seconds"] += r["duration_ms"] / 1000
        t["cpu_seconds"] += r["cpu_seconds"]
        t["memory_peak_mb"] = max(t["memory_peak_mb"], r["memory_peak_mb"])
    for t in totals.values():
        seconds = t["duration_seconds"]
        t["cpu_cores"] = round(t["cpu_seconds"] / seconds, 2) if seconds >= MIN_SECONDS_FOR_CPU else None
        t["duration_seconds"] = round(seconds, 3)
        t["cpu_seconds"] = round(t["cpu_seconds"], 3)
    return list(totals.values())
