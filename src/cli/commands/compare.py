"""CLI command for comparing execution results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import click  # type: ignore[import-not-found]

from orchestrator.analyzer.comparison_reporter import ComparisonReporter  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]

from .. import CLIContext

_LOG = get_logger("cli.compare")


def _load_execution(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@click.command(name="compare")
@click.argument("execution_ids", nargs=-1)
@click.option(
    "--metric",
    type=str,
    default="p95_latency_ms",
    show_default=True,
    help="Metric key to compare (from report summary or metrics).",
)
@click.option(
    "--artifacts-dir",
    type=click.Path(path_type=Path),
    default=Path("artifacts"),
    show_default=True,
    help="Directory containing execution records.",
)
@click.option(
    "--limit",
    type=int,
    default=5,
    show_default=True,
    help="Limit number of executions shown in the comparison table.",
)
@click.pass_obj
def compare_command(
    ctx: CLIContext,
    execution_ids: List[str],
    metric: str,
    artifacts_dir: Path,
    limit: int,
) -> None:
    """Compare multiple executions across a selected metric."""

    artifacts_root = artifacts_dir if artifacts_dir.is_absolute() else Path.cwd() / artifacts_dir
    executions_dir = artifacts_root / "executions"

    if not executions_dir.exists():
        raise click.ClickException(f"No execution data found at {executions_dir}.")

    candidates = sorted(executions_dir.glob("*.json"), key=lambda path: path.stat().st_mtime)
    if execution_ids:
        id_set = {item for item in execution_ids}
        selected = [path for path in candidates if path.stem in id_set]
        missing = id_set - {path.stem for path in selected}
        if missing:
            raise click.ClickException(f"Executions not found: {', '.join(sorted(missing))}")
    else:
        selected = candidates

    if not selected:
        raise click.ClickException("No execution records selected for comparison.")

    records = [_load_execution(path) for path in selected[-limit:]]
    reporter = ComparisonReporter(metric=metric)
    table = reporter.build_table(records)
    summary = reporter.build_summary(records)

    if not table:
        raise click.ClickException(f"Metric '{metric}' not found in selected executions.")

    click.echo(f"Comparison on metric '{metric}':")
    for row in table:
        click.echo(" | ".join(row))

    if summary:
        click.echo("")
        click.echo(summary)