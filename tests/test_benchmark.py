import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from src import config
from src.benchmark import max_prediction_gap, run_benchmark


def _tiny_model_and_rows(n: int = 200) -> tuple[XGBClassifier, pd.DataFrame]:
    rng = np.random.default_rng(0)
    rows = pd.DataFrame(rng.normal(size=(n, len(config.FEATURES))), columns=config.FEATURES)
    y = (rows["pay_0"] > 0).astype(int)
    model = XGBClassifier(n_estimators=5, max_depth=2).fit(rows, y)
    return model, rows


def test_benchmark_covers_online_and_batch_modes():
    model, rows = _tiny_model_and_rows()
    results = run_benchmark(
        model, rows, batch_sizes=(8, 64), online_rows=20, thread_options=(1,), min_seconds=0.01
    )
    modes = [(r["mode"], r["batch_size"]) for r in results]
    assert modes == [("online", 1), ("online_numpy", 1), ("batch", 8), ("batch", 64), ("batch", 200)]
    for r in results:
        assert r["rows_per_second"] > 0
        assert r["latency_ms_p50"] <= r["latency_ms_p95"] <= r["latency_ms_p99"]
        assert r["rows"] == r["calls"] * r["batch_size"]


def test_numpy_path_gives_the_same_predictions():
    model, rows = _tiny_model_and_rows()
    assert max_prediction_gap(model, rows) < 1e-6
