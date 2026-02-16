"""Helpers for comparing multiple test executions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.analyzer.comparison")


@dataclass
class ComparisonEntry:
    execution_id: str
    scenario: str
    metric_value: Optional[float]
    summary: Dict[str, str]
    path: str


class ComparisonReporter:
    """Build comparison tables for test executions."""

    def __init__(self, metric: str) -> None:
        self.metric = metric

    def _extract_metric(self, record: dict) -> Optional[float]:
        report = record.get("report", {})
        summary = report.get("summary", {})
        metrics = report.get("metrics", {})

        value = summary.get(self.metric)
        if value is None:
            value = metrics.get(self.metric)
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _make_entry(self, record: dict) -> ComparisonEntry:
        execution_id = record.get("execution", {}).get("execution_id") or record.get("report", {}).get("id")
        scenario = record.get("scenario", "unknown")
        metric_value = self._extract_metric(record)
        report = record.get("report", {})
        return ComparisonEntry(
            execution_id=execution_id or "unknown",
            scenario=scenario,
            metric_value=metric_value,
            summary={k: str(v) for k, v in report.get("summary", {}).items()},
            path=report.get("path", ""),
        )

    def build_table(self, records: Iterable[dict]) -> List[List[str]]:
        entries = [self._make_entry(record) for record in records]
        valid_entries = [entry for entry in entries if entry.metric_value is not None]
        if not valid_entries:
            return []

        valid_entries.sort(key=lambda entry: entry.metric_value)  # ascending by default
        table = [["Execution", "Scenario", self.metric, "Report"]]
        for entry in valid_entries:
            table.append(
                [
                    entry.execution_id,
                    entry.scenario,
                    f"{entry.metric_value:.2f}",
                    entry.path,
                ]
            )
        return table

    def build_summary(self, records: Iterable[dict]) -> str:
        entries = [self._make_entry(record) for record in records]
        valid_entries = [entry for entry in entries if entry.metric_value is not None]
        if not valid_entries:
            return ""

        best = min(valid_entries, key=lambda entry: entry.metric_value)
        worst = max(valid_entries, key=lambda entry: entry.metric_value)
        delta = worst.metric_value - best.metric_value
        direction = "lower" if self.metric.endswith("latency_ms") or self.metric.endswith("error_rate_pct") else "higher"

        return (
            f"Best {self.metric}: {best.metric_value:.2f} (execution {best.execution_id})\n"
            f"Worst {self.metric}: {worst.metric_value:.2f} (execution {worst.execution_id})\n"
            f"Spread: {delta:.2f} ({direction} is better)"
        )
