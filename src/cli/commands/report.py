"""CLI command to inspect generated performance reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import click  # type: ignore[import-not-found]

from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("cli.report")


@click.command(name="report")
@click.option(
    "--artifacts-dir",
    type=click.Path(path_type=Path),
    default=Path("artifacts"),
    show_default=True,
    help="Directory containing execution artifacts.",
)
@click.option(
    "--execution-id",
    type=str,
    help="Specific execution identifier to display.",
)
@click.option(
    "--list",
    "list_only",
    is_flag=True,
    help="List available executions instead of showing a single report.",
)
@click.pass_context
def report_command(
    ctx: click.Context,
    artifacts_dir: Path,
    execution_id: Optional[str],
    list_only: bool,
) -> None:
    """Display metadata about generated reports and optionally list available executions."""

    artifacts_root = artifacts_dir if artifacts_dir.is_absolute() else Path.cwd() / artifacts_dir
    executions_dir = artifacts_root / "executions"

    if not executions_dir.exists():
        raise click.ClickException(
            f"No execution artifacts found at {executions_dir}. Run 'run' first."
        )

    execution_files = sorted(executions_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not execution_files:
        raise click.ClickException("No execution records available. Run 'run' first.")

    if list_only or not execution_id:
        click.echo("Available execution records (most recent first):")
        for path in execution_files:
            payload = json.loads(path.read_text(encoding="utf-8"))
            summary = payload.get("report", {}).get("summary", {})
            click.echo(
                f"- {path.stem}: scenario={payload.get('scenario')} status={payload.get('execution', {}).get('status')} "
                f"p95={summary.get('p95_latency_ms', 'n/a')} url={payload.get('report', {}).get('path')}"
            )
        if not execution_id:
            return

    target_file = executions_dir / f"{execution_id}.json"
    if not target_file.exists():
        raise click.ClickException(f"Execution '{execution_id}' not found in {executions_dir}.")

    payload = json.loads(target_file.read_text(encoding="utf-8"))
    report_info = payload.get("report", {})
    click.echo(f"Execution: {execution_id}")
    click.echo(f" Scenario: {payload.get('scenario')}")
    click.echo(f" Status: {payload.get('execution', {}).get('status')}")
    click.echo(f" Report: {report_info.get('path')}")
    click.echo(" Summary metrics:")
    for key, value in report_info.get("summary", {}).items():
        click.echo(f"  - {key}: {value}")
