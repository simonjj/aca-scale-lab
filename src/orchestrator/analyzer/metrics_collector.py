"""Collect performance metrics after executing a load test."""

from __future__ import annotations

import json
import subprocess
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from models.entities import (  # type: ignore[import-not-found]
    LoadTestScenario,
    TestConfiguration,
    TestExecution,
    TestReport,
)
from models.exceptions import HarnessError  # type: ignore[import-not-found]
from services.azure_auth import AzureContext  # type: ignore[import-not-found]
from utils.az_cli import resolve_az_binary  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]
from .cost_estimator import CostEstimator  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.analyzer.metrics")


class MetricsCollector:
    """Derive metrics and summary insights for a load test execution."""

    def __init__(self, credential: Any, azure_context: AzureContext) -> None:
        self.credential = credential
        self.azure_context = azure_context
        self._cost_estimator = CostEstimator()

    def collect(
        self,
        config: TestConfiguration,
        execution: TestExecution,
        scenario: LoadTestScenario,
    ) -> TestReport:
        if not execution.execution_id:
            raise HarnessError("Execution identifier is required for metrics collection.")

        # Try to fetch real ALT metrics when the run completed against Azure
        alt_stats: Optional[Dict[str, Any]] = None
        if execution.load_test_status not in ("simulated",) and config.load_testing_resource and config.deployment:
            alt_stats = self._fetch_alt_statistics(
                resource_name=config.load_testing_resource.resource_name,
                resource_group=config.deployment.resource_group,
                test_run_id=execution.execution_id,
            )

        if alt_stats:
            metrics_payload, summary, recommendations = self._build_from_alt(
                alt_stats, execution, scenario, config,
            )
        else:
            metrics_payload, summary, recommendations = self._build_synthetic(
                execution, scenario, config,
            )

        report_id = f"report-{uuid.uuid4().hex[:8]}"
        _LOG.info(
            "Metrics collected for execution %s: latency p95=%sms throughput=%srps (source=%s)",
            execution.execution_id,
            summary["p95_latency_ms"],
            summary["throughput_rps"],
            "ALT" if alt_stats else "synthetic",
        )

        return TestReport(
            report_id=report_id,
            execution_id=execution.execution_id,
            summary={key: str(value) for key, value in summary.items()},
            metrics=metrics_payload,
            recommendations=recommendations,
        )

    # ------------------------------------------------------------------
    # Real ALT metrics
    # ------------------------------------------------------------------

    def _fetch_alt_statistics(
        self,
        resource_name: str,
        resource_group: str,
        test_run_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Fetch ALT statistics from ``testRunStatistics`` or the metrics API.

        ALT may take up to ~30 seconds to finalise statistics after a run ends,
        so we retry a few times before falling back to the metrics API.
        """
        az = resolve_az_binary()
        command = [
            az, "load", "test-run", "show",
            "--load-test-resource", resource_name,
            "--resource-group", resource_group,
            "--test-run-id", test_run_id,
            "--output", "json",
        ]

        # Retry up to 10 times with 30s intervals (~5 min total) for stats to appear.
        # ALT can take several minutes to finalise statistics after long test runs.
        max_attempts = 10
        wait_secs = 30
        for attempt in range(max_attempts):
            if attempt > 0:
                _LOG.info("Waiting %ds for ALT statistics to finalise (attempt %d/%d)…", wait_secs, attempt + 1, max_attempts)
                time.sleep(wait_secs)

            _LOG.info("Fetching ALT statistics: %s", " ".join(command))
            try:
                result = subprocess.run(command, check=True, capture_output=True, text=True)
                payload = json.loads(result.stdout or "{}")
                stats = payload.get("testRunStatistics")
                if stats and isinstance(stats, dict) and any(
                    v.get("sampleCount", 0) > 0 for v in stats.values() if isinstance(v, dict)
                ):
                    return stats
                run_status = payload.get("status", "").upper()
                if run_status in ("FAILED", "CANCELLED"):
                    _LOG.warning("ALT test run status is %s; skipping further retries.", run_status)
                    break
            except (FileNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
                _LOG.warning("Failed to fetch ALT test-run show (%s).", exc)

        # Fallback: build stats from the metrics API
        _LOG.info("testRunStatistics unavailable after retries; querying ALT metrics API.")
        return self._fetch_alt_metrics_api(az, resource_name, resource_group, test_run_id)

    def _fetch_alt_metrics_api(
        self,
        az: str,
        resource_name: str,
        resource_group: str,
        test_run_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Build a ``testRunStatistics``-compatible dict from the ALT metrics API."""
        base = [
            az, "load", "test-run", "metrics", "list",
            "--load-test-resource", resource_name,
            "--resource-group", resource_group,
            "--test-run-id", test_run_id,
            "--metric-namespace", "LoadTestRunMetrics",
            "--output", "json",
        ]

        def _sum_metric(name: str, agg: str) -> float:
            cmd = base + ["--metric-name", name, "--aggregation", agg]
            try:
                r = subprocess.run(cmd, check=True, capture_output=True, text=True)
                data = json.loads(r.stdout or "{}")
                values = []
                for series in data.get("value", []):
                    for ts in series.get("timeseries", []):
                        for dp in ts.get("data", []):
                            v = dp.get("value")
                            if v is not None:
                                values.append(float(v))
                return sum(values) if agg == "Total" else (sum(values) / len(values) if values else 0)
            except Exception:
                return 0

        total_requests = _sum_metric("TotalRequests", "Total")
        if total_requests == 0:
            _LOG.warning("ALT metrics API returned 0 requests; falling back to synthetic.")
            return None

        total_errors = _sum_metric("Errors", "Total")
        avg_rt = _sum_metric("ResponseTime", "Average")
        p90_rt = _sum_metric("ResponseTime", "Percentile90")
        p95_rt = _sum_metric("ResponseTime", "Percentile95")
        p99_rt = _sum_metric("ResponseTime", "Percentile99")

        # Approximate throughput from total requests / duration
        run_show_cmd = [
            az, "load", "test-run", "show",
            "--load-test-resource", resource_name,
            "--resource-group", resource_group,
            "--test-run-id", test_run_id,
            "--output", "json",
        ]
        duration_secs = 120.0
        try:
            r = subprocess.run(run_show_cmd, check=True, capture_output=True, text=True)
            show = json.loads(r.stdout or "{}")
            start = show.get("startDateTime", "")
            end = show.get("endDateTime", "")
            if start and end:
                from datetime import datetime as _dt
                fmt = "%Y-%m-%dT%H:%M:%SZ"
                try:
                    duration_secs = max(1.0, (_dt.strptime(end, fmt) - _dt.strptime(start, fmt)).total_seconds())
                except ValueError:
                    pass
        except Exception:
            pass

        throughput = total_requests / duration_secs
        error_pct = (total_errors / total_requests * 100) if total_requests > 0 else 0

        return {
            "Total": {
                "sampleCount": total_requests,
                "errorCount": total_errors,
                "errorPct": round(error_pct, 2),
                "meanResTime": round(avg_rt, 1),
                "medianResTime": round(avg_rt, 1),
                "minResTime": 0,
                "maxResTime": 0,
                "pct1ResTime": round(p90_rt, 1),
                "pct2ResTime": round(p95_rt, 1),
                "pct3ResTime": round(p99_rt, 1),
                "throughput": round(throughput, 2),
                "transaction": "Total",
            }
        }

    def _build_from_alt(
        self,
        alt_stats: Dict[str, Any],
        execution: TestExecution,
        scenario: LoadTestScenario,
        config: TestConfiguration,
    ) -> tuple[Dict[str, float], Dict[str, Any], list[str]]:
        """Build metrics payload from real Azure Load Testing statistics."""
        # Use the "Total" aggregate; fall back to first transaction
        totals = alt_stats.get("Total") or next(iter(alt_stats.values()), {})

        throughput = float(totals.get("throughput", 0))
        p95_latency = float(totals.get("pct2ResTime", 0))   # pct2 = 95th percentile
        p99_latency = float(totals.get("pct3ResTime", 0))   # pct3 = 99th percentile
        p90_latency = float(totals.get("pct1ResTime", 0))   # pct1 = 90th percentile
        mean_latency = float(totals.get("meanResTime", 0))
        median_latency = float(totals.get("medianResTime", 0))
        min_latency = float(totals.get("minResTime", 0))
        max_latency = float(totals.get("maxResTime", 0))
        sample_count = float(totals.get("sampleCount", 0))
        error_count = float(totals.get("errorCount", 0))
        error_pct = float(totals.get("errorPct", 0))

        summary: Dict[str, Any] = {
            "p95_latency_ms": round(p95_latency, 2),
            "p99_latency_ms": round(p99_latency, 2),
            "p90_latency_ms": round(p90_latency, 2),
            "avg_latency_ms": round(mean_latency, 2),
            "median_latency_ms": round(median_latency, 2),
            "min_latency_ms": round(min_latency, 2),
            "max_latency_ms": round(max_latency, 2),
            "throughput_rps": round(throughput, 2),
            "error_rate_pct": round(error_pct, 2),
            "status": execution.load_test_status,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "metrics_source": "azure_load_testing",
        }

        metrics_payload: Dict[str, float] = {
            "throughput_rps": round(throughput, 2),
            "p90_latency_ms": round(p90_latency, 2),
            "p95_latency_ms": round(p95_latency, 2),
            "p99_latency_ms": round(p99_latency, 2),
            "mean_latency_ms": round(mean_latency, 2),
            "median_latency_ms": round(median_latency, 2),
            "min_latency_ms": round(min_latency, 2),
            "max_latency_ms": round(max_latency, 2),
            "requests_total": sample_count,
            "errors_total": error_count,
            "error_rate_pct": round(error_pct, 2),
        }

        # Per-transaction breakdown
        for txn_name, txn_data in alt_stats.items():
            if txn_name == "Total":
                continue
            prefix = txn_name.replace(" ", "_").lower()
            metrics_payload[f"{prefix}_throughput_rps"] = round(float(txn_data.get("throughput", 0)), 2)
            metrics_payload[f"{prefix}_p95_ms"] = round(float(txn_data.get("pct2ResTime", 0)), 2)
            metrics_payload[f"{prefix}_errors"] = float(txn_data.get("errorCount", 0))

        cost_breakdown = self._cost_estimator.estimate(config.deployment, scenario)
        if cost_breakdown:
            metrics_payload["estimated_hourly_cost"] = cost_breakdown.total_hourly
            metrics_payload["estimated_run_cost"] = cost_breakdown.total_estimated
            summary["cost_notes"] = cost_breakdown.notes

        recommendations = self._generate_recommendations(summary, cost_breakdown)

        return metrics_payload, summary, recommendations

    # ------------------------------------------------------------------
    # Synthetic fallback (no live ALT data)
    # ------------------------------------------------------------------

    def _build_synthetic(
        self,
        execution: TestExecution,
        scenario: LoadTestScenario,
        config: TestConfiguration,
    ) -> tuple[Dict[str, float], Dict[str, Any], list[str]]:
        """Generate estimated metrics when ALT data is not available."""
        baseline_latency = max(80, scenario.virtual_users * 2)
        latency_p95 = baseline_latency if execution.load_test_status != "simulated" else baseline_latency * 1.2
        avg_latency = latency_p95 * 0.75
        throughput = max(1.0, scenario.virtual_users * 60 / max(1, scenario.duration_minutes))
        error_rate = 0.5 if execution.load_test_status == "simulated" else 0.1

        summary: Dict[str, Any] = {
            "p95_latency_ms": round(latency_p95, 2),
            "avg_latency_ms": round(avg_latency, 2),
            "throughput_rps": round(throughput, 2),
            "error_rate_pct": round(error_rate, 2),
            "status": execution.load_test_status,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "metrics_source": "synthetic",
        }

        total_requests = int(throughput * scenario.duration_minutes * 60)
        errors = int(total_requests * (error_rate / 100)) if error_rate else 0

        cost_breakdown = self._cost_estimator.estimate(config.deployment, scenario)

        metrics_payload: Dict[str, float] = {
            "throughput_rps": summary["throughput_rps"],
            "p95_latency_ms": summary["p95_latency_ms"],
            "requests_total": float(total_requests),
            "errors_total": float(errors),
        }
        if cost_breakdown:
            metrics_payload["estimated_hourly_cost"] = cost_breakdown.total_hourly
            metrics_payload["estimated_run_cost"] = cost_breakdown.total_estimated
            summary["cost_notes"] = cost_breakdown.notes

        recommendations = self._generate_recommendations(summary, cost_breakdown)

        return metrics_payload, summary, recommendations

    # ------------------------------------------------------------------
    # Recommendations engine
    # ------------------------------------------------------------------

    @staticmethod
    def _generate_recommendations(summary: Dict[str, Any], cost_breakdown: Any) -> list[str]:
        recommendations: list[str] = []
        p95 = float(summary.get("p95_latency_ms", 0))
        error_rate = float(summary.get("error_rate_pct", 0))
        if p95 > 500:
            recommendations.append("P95 latency exceeds 500 ms — investigate scaling rules or increase replica count.")
        elif p95 > 200:
            recommendations.append("P95 latency is elevated (>200 ms); consider increasing compute or adding replicas.")
        if error_rate > 5:
            recommendations.append("Error rate exceeds 5 % — inspect application logs and health endpoints.")
        elif error_rate > 1:
            recommendations.append("Error rate above 1 % — review application logs for intermittent failures.")
        if cost_breakdown and cost_breakdown.compute_hourly > 1.0:
            recommendations.append("Compute spend is elevated; consider lowering max replicas or moving to consumption.")
        if not recommendations:
            recommendations.append("Performance metrics are within expected thresholds.")
        return recommendations
