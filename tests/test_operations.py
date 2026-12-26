import logging

import pytest
from prometheus_client import generate_latest

from src import config, monitoring, pipeline
from src.logging_utils import STAGE_RUNS, stage
from src.monitoring import build_operations_registry
from src.resources import ResourceSampler, aggregate_stages


def _run(name, status="success", ms=1000.0, cpu=0.5, mem=100.0):
    return {"stage": name, "status": status, "duration_ms": ms, "cpu_seconds": cpu, "memory_peak_mb": mem}


def test_sampler_sees_the_memory_a_stage_allocates():
    before = ResourceSampler().start().stop()["memory_peak_mb"]
    sampler = ResourceSampler().start()
    block = b"x" * (80 * 2**20)
    peak = sampler.stop()["memory_peak_mb"]
    assert len(block) and peak - before > 60


def test_aggregate_sums_time_and_keeps_the_highest_memory_peak():
    runs = [_run("drift", mem=100), _run("drift", mem=300), _run("inference", ms=5, cpu=0.016)]
    drift, inference = aggregate_stages(runs)
    assert (drift["runs"], drift["duration_seconds"], drift["memory_peak_mb"]) == (2, 2.0, 300)
    assert drift["cpu_cores"] == 0.5
    assert inference["cpu_cores"] is None  # too short for the CPU clock


def test_blocked_batch_is_not_an_infrastructure_failure():
    stages = aggregate_stages([_run("data_validation", "blocked"), _run("training", "failed")])
    reg = build_operations_registry(stages)
    assert reg.get_sample_value("credit_pipeline_stage_success", {"stage": "data_validation"}) == 1
    assert reg.get_sample_value("credit_pipeline_stage_success", {"stage": "training"}) == 0
    assert (
        reg.get_sample_value("credit_pipeline_stage_memory_peak_bytes", {"stage": "training"}) == 100 * 2**20
    )
    assert reg.get_sample_value("credit_pipeline_memory_budget_bytes") == config.MEMORY_BUDGET_MB * 2**20


def test_failed_stage_is_recorded_and_reraised():
    STAGE_RUNS.clear()
    with pytest.raises(ValueError), stage(logging.getLogger("t"), "boom") as info:
        info["status"] = "blocked"
        raise ValueError("x")
    assert STAGE_RUNS[-1]["stage"] == "boom"
    assert STAGE_RUNS[-1]["status"] == "failed"


def test_failed_pipeline_still_reports_to_its_own_job(monkeypatch, tmp_path):
    STAGE_RUNS.clear()
    pushed = []
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(
        monitoring, "_push", lambda reg, job: pushed.append((job, generate_latest(reg).decode()))
    )
    monkeypatch.setattr("sys.argv", ["pipeline"])

    def broken():
        raise ConnectionError("source is down")

    monkeypatch.setattr(pipeline, "run_ingestion", broken)
    with pytest.raises(ConnectionError):
        pipeline.main()
    assert [job for job, _ in pushed] == ["sentrix_operations"]
    assert 'credit_pipeline_stage_success{stage="pipeline"} 0.0' in pushed[0][1]
    assert (tmp_path / "operations.json").exists()
