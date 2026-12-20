"""Inference throughput baseline: scoring row by row (online) vs. in batches.

    python -m src.benchmark              # writes reports/throughput_benchmark.json

The pipeline scores each monthly batch in a single call. A real-time credit API would score one
application per request instead. This benchmark measures both regimes on the same model and the
same rows, so the capacity of each deployment option has a measured baseline:

* online: one ``predict_proba`` call per application, with a 1-row DataFrame (what an API does);
* online_numpy: one call per application with a float32 row and ``Booster.inplace_predict``;
* batch: calls of 8 up to all rows at once.

Each configuration runs with 1 thread and with all cores. Numbers depend on the machine, so the
hardware and library versions are saved with the results.
"""

from __future__ import annotations

import json
import os
import platform
import time
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import sklearn
import xgboost
from xgboost import XGBClassifier

from . import config
from .drift_simulation import batch_path

BATCH_SIZES = (8, 32, 128, 512, 2048)
ONLINE_ROWS = 2000  # rows scored one by one (the full set would take minutes per config)
MIN_SECONDS = 2.0  # each batch size repeats over the data until at least this long
OUTPUT_FILE = config.REPORTS_DIR / "throughput_benchmark.json"


def load_rows() -> pd.DataFrame:
    """All rows of the valid production batches (the quarantined batch is not scored)."""
    frames = [pd.read_csv(batch_path(spec["month"]))[config.FEATURES] for spec in config.DRIFT_SCHEDULE]
    return pd.concat(frames, ignore_index=True)


def _summary(latencies_s: list[float], rows_per_call: int, mode: str, size: int, threads: int) -> dict:
    lat_ms = np.asarray(latencies_s) * 1000
    total_rows = rows_per_call * len(lat_ms)
    return {
        "mode": mode,
        "batch_size": size,
        "threads": threads,
        "calls": len(lat_ms),
        "rows": total_rows,
        "rows_per_second": round(total_rows / lat_ms.sum() * 1000, 1),
        "latency_ms_p50": round(float(np.percentile(lat_ms, 50)), 4),
        "latency_ms_p95": round(float(np.percentile(lat_ms, 95)), 4),
        "latency_ms_p99": round(float(np.percentile(lat_ms, 99)), 4),
        "ms_per_1k_rows": round(float(lat_ms.sum() / total_rows * 1000), 3),
    }


def bench_online(model: XGBClassifier, rows: pd.DataFrame, n_rows: int, threads: int) -> dict:
    """One call per application with a 1-row DataFrame, as a request/response API would do."""
    sample = rows.iloc[:n_rows]
    singles = [sample.iloc[[i]] for i in range(len(sample))]  # built outside the timed loop
    model.predict_proba(singles[0])  # warm-up
    latencies = []
    for one in singles:
        t0 = time.perf_counter()
        model.predict_proba(one)
        latencies.append(time.perf_counter() - t0)
    return _summary(latencies, 1, "online", 1, threads)


def bench_online_numpy(model: XGBClassifier, rows: pd.DataFrame, n_rows: int, threads: int) -> dict:
    """One call per application, skipping pandas: a float32 row in ``config.FEATURES`` order
    scored with ``Booster.inplace_predict``. Same predictions, without the DataFrame conversion
    that dominates the cost of a 1-row call. The API must then enforce the column order itself
    (the data contract does that)."""
    booster = model.get_booster()
    booster.set_param({"nthread": threads})
    arr = rows.iloc[:n_rows][config.FEATURES].to_numpy(dtype=np.float32)
    singles = [arr[i : i + 1] for i in range(len(arr))]
    booster.inplace_predict(singles[0])  # warm-up
    latencies = []
    for one in singles:
        t0 = time.perf_counter()
        booster.inplace_predict(one)
        latencies.append(time.perf_counter() - t0)
    return _summary(latencies, 1, "online_numpy", 1, threads)


def max_prediction_gap(model: XGBClassifier, rows: pd.DataFrame) -> float:
    """Largest difference between the pandas path and the numpy/inplace path (expected 0)."""
    via_pandas = model.predict_proba(rows[config.FEATURES])[:, 1]
    via_numpy = model.get_booster().inplace_predict(rows[config.FEATURES].to_numpy(dtype=np.float32))
    return float(np.abs(via_pandas - via_numpy).max())


def bench_batch(
    model: XGBClassifier, rows: pd.DataFrame, size: int, threads: int, min_seconds: float = MIN_SECONDS
) -> dict:
    """Calls of ``size`` rows over the data, repeated until ``min_seconds`` have been measured."""
    size = min(size, len(rows))
    n_chunks = len(rows) // size
    chunks = [rows.iloc[i * size : (i + 1) * size] for i in range(n_chunks)]
    model.predict_proba(chunks[0])  # warm-up
    latencies: list[float] = []
    elapsed = 0.0
    while elapsed < min_seconds or len(latencies) < 10:
        for chunk in chunks:
            t0 = time.perf_counter()
            model.predict_proba(chunk)
            latencies.append(time.perf_counter() - t0)
            elapsed += latencies[-1]
            if elapsed >= min_seconds and len(latencies) >= 10:
                break
    return _summary(latencies, size, "batch", size, threads)


def run_benchmark(
    model: XGBClassifier,
    rows: pd.DataFrame,
    batch_sizes: tuple[int, ...] = BATCH_SIZES,
    online_rows: int = ONLINE_ROWS,
    thread_options: tuple[int, ...] | None = None,
    min_seconds: float = MIN_SECONDS,
) -> list[dict]:
    if thread_options is None:
        thread_options = tuple(sorted({1, os.cpu_count() or 1}))
    results = []
    for threads in thread_options:
        model.set_params(n_jobs=threads)
        results.append(bench_online(model, rows, min(online_rows, len(rows)), threads))
        results.append(bench_online_numpy(model, rows, min(online_rows, len(rows)), threads))
        for size in (*batch_sizes, len(rows)):
            results.append(bench_batch(model, rows, size, threads, min_seconds))
    return results


def environment() -> dict:
    return {
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "xgboost": xgboost.__version__,
        "pandas": pd.__version__,
        "scikit-learn": sklearn.__version__,
    }


def _table(results: list[dict]) -> str:
    lines = [
        "| modo | batch | threads | linhas/s | p50 (ms) | p95 (ms) | ms / 1k linhas |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['mode']} | {r['batch_size']} | {r['threads']} | {r['rows_per_second']:,.0f} | "
            f"{r['latency_ms_p50']:.3f} | {r['latency_ms_p95']:.3f} | {r['ms_per_1k_rows']:.2f} |"
        )
    return "\n".join(lines)


def main() -> None:
    from .train import load_model

    model, meta = load_model()
    rows = load_rows()
    results = run_benchmark(model, rows)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": f"{meta['model_name']} v{meta['version']}",
        "rows_available": len(rows),
        "online_rows": min(ONLINE_ROWS, len(rows)),
        "max_prediction_gap_pandas_vs_numpy": max_prediction_gap(model, rows),
        "environment": environment(),
        "results": results,
    }
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(_table(results))
    print(f"\nSaved to {OUTPUT_FILE.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
