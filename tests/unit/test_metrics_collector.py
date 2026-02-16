"""Unit tests for the MetricsCollector."""

from __future__ import annotations

import json
from unittest.mock import patch, MagicMock

import pytest

import sys
from pathlib import Path

# Ensure src is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from models.entities import (
    ApplicationConfiguration,
    CleanupConfiguration,
    DeploymentConfiguration,
    LoadTestingConfiguration,
    LoadTestScenario,
    ScalingConfiguration,
    TestConfiguration,
    TestExecution,
)
from orchestrator.analyzer.metrics_collector import MetricsCollector


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_config(*, with_alt: bool = True) -> TestConfiguration:
    deploy = DeploymentConfiguration(
        compute_type="consumption",
        resource_group="myloadtestrg",
        location="centralus",
        container_env_name="test-env",
        scaling=ScalingConfiguration(),
    )
    alt = LoadTestingConfiguration(resource_name="myloadtest", location="centralus") if with_alt else None
    return TestConfiguration(
        name="test-config",
        description="unit test config",
        application=ApplicationConfiguration(
            app_type="external_url",
            external_url="https://example.azurecontainerapps.io/",
            port=443,
        ),
        deployment=deploy,
        scenarios=[
            LoadTestScenario(
                name="baseline",
                scenario_type="baseline",
                duration_minutes=2,
                virtual_users=10,
                ramp_up_time=10,
            ),
        ],
        load_testing_resource=alt,
        cleanup=CleanupConfiguration(auto_cleanup=False),
        metadata={"name": "test-config"},
    )


def _make_execution(*, simulated: bool = False) -> TestExecution:
    return TestExecution(
        test_id="test-baseline",
        execution_id="run-abc12345",
        status="done" if not simulated else "simulated",
        load_test_status="done" if not simulated else "simulated",
    )


SAMPLE_ALT_STATS = {
    "Baseline Request": {
        "errorCount": 0.0,
        "errorPct": 0.0,
        "maxResTime": 380.0,
        "meanResTime": 31.0,
        "medianResTime": 31.0,
        "minResTime": 23.0,
        "pct1ResTime": 35.0,
        "pct2ResTime": 37.0,
        "pct3ResTime": 39.0,
        "pct75ResTime": 32.0,
        "sampleCount": 36951.0,
        "throughput": 302.877,
        "transaction": "Baseline Request",
    },
    "Total": {
        "errorCount": 0.0,
        "errorPct": 0.0,
        "maxResTime": 380.0,
        "meanResTime": 31.0,
        "medianResTime": 31.0,
        "minResTime": 23.0,
        "pct1ResTime": 35.0,
        "pct2ResTime": 37.0,
        "pct3ResTime": 39.0,
        "pct75ResTime": 32.0,
        "sampleCount": 36951.0,
        "throughput": 302.877,
        "transaction": "Total",
    },
}


# ---------------------------------------------------------------------------
# Tests: real ALT path
# ---------------------------------------------------------------------------

class TestMetricsCollectorALT:
    """Tests for the real Azure Load Testing metrics path."""

    def test_collect_with_alt_stats(self):
        """When ALT stats are available, report should use real data."""
        config = _make_config()
        execution = _make_execution()
        scenario = config.scenarios[0]

        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        with patch.object(collector, "_fetch_alt_statistics", return_value=SAMPLE_ALT_STATS):
            report = collector.collect(config, execution, scenario)

        assert report.summary["metrics_source"] == "azure_load_testing"
        assert float(report.summary["p95_latency_ms"]) == 37.0
        assert float(report.summary["avg_latency_ms"]) == 31.0
        assert report.metrics["requests_total"] == 36951.0
        assert report.metrics["errors_total"] == 0.0
        assert report.metrics["throughput_rps"] == 302.88
        assert report.metrics["error_rate_pct"] == 0.0

    def test_alt_per_transaction_metrics(self):
        """Per-transaction breakdown should appear in metrics."""
        config = _make_config()
        execution = _make_execution()
        scenario = config.scenarios[0]
        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        with patch.object(collector, "_fetch_alt_statistics", return_value=SAMPLE_ALT_STATS):
            report = collector.collect(config, execution, scenario)

        assert "baseline_request_throughput_rps" in report.metrics
        assert report.metrics["baseline_request_p95_ms"] == 37.0

    def test_alt_recommendations_clean(self):
        """With good metrics, recommendations should be positive."""
        config = _make_config()
        execution = _make_execution()
        scenario = config.scenarios[0]
        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        with patch.object(collector, "_fetch_alt_statistics", return_value=SAMPLE_ALT_STATS):
            report = collector.collect(config, execution, scenario)

        assert any("within expected" in r for r in report.recommendations)


# ---------------------------------------------------------------------------
# Tests: synthetic fallback
# ---------------------------------------------------------------------------

class TestMetricsCollectorSynthetic:
    """Tests for the synthetic metrics fallback path."""

    def test_collect_simulated_execution(self):
        """Simulated executions should return synthetic data."""
        config = _make_config()
        execution = _make_execution(simulated=True)
        scenario = config.scenarios[0]

        collector = MetricsCollector(credential=None, azure_context=MagicMock())
        report = collector.collect(config, execution, scenario)

        assert report.summary["metrics_source"] == "synthetic"
        assert float(report.summary["p95_latency_ms"]) > 0
        assert report.metrics["requests_total"] > 0

    def test_collect_no_alt_resource(self):
        """Without ALT config, should fall back to synthetic."""
        config = _make_config(with_alt=False)
        execution = _make_execution()
        scenario = config.scenarios[0]

        collector = MetricsCollector(credential=None, azure_context=MagicMock())
        report = collector.collect(config, execution, scenario)

        assert report.summary["metrics_source"] == "synthetic"

    def test_collect_alt_fetch_failure(self):
        """If ALT fetch fails, should gracefully fall back to synthetic."""
        config = _make_config()
        execution = _make_execution()
        scenario = config.scenarios[0]

        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        with patch.object(collector, "_fetch_alt_statistics", return_value=None):
            report = collector.collect(config, execution, scenario)

        assert report.summary["metrics_source"] == "synthetic"


# ---------------------------------------------------------------------------
# Tests: edge cases
# ---------------------------------------------------------------------------

class TestMetricsCollectorEdge:
    """Edge case tests."""

    def test_missing_execution_id_raises(self):
        """Should raise HarnessError if execution_id is empty."""
        config = _make_config()
        execution = TestExecution(test_id="x", execution_id="", status="done")
        scenario = config.scenarios[0]
        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        from models.exceptions import HarnessError
        with pytest.raises(HarnessError):
            collector.collect(config, execution, scenario)

    def test_report_has_required_fields(self):
        """Report should always contain required fields."""
        config = _make_config()
        execution = _make_execution()
        scenario = config.scenarios[0]
        collector = MetricsCollector(credential=None, azure_context=MagicMock())

        with patch.object(collector, "_fetch_alt_statistics", return_value=SAMPLE_ALT_STATS):
            report = collector.collect(config, execution, scenario)

        assert report.report_id.startswith("report-")
        assert report.execution_id == "run-abc12345"
        assert isinstance(report.summary, dict)
        assert isinstance(report.metrics, dict)
        assert isinstance(report.recommendations, list)
        assert len(report.recommendations) > 0
