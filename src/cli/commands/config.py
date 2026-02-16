"""CLI command to view and update deployment compute settings."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import click  # type: ignore[import-not-found]
import yaml  # type: ignore[import-not-found]

from utils.logging import get_logger  # type: ignore[import-not-found]

from .. import CLIContext

_LOG = get_logger("cli.config")


def _require_config_path(ctx: CLIContext) -> Path:
    return ctx.require_config_path()


def _load_mutable(ctx: CLIContext, path: Path) -> dict:
    data = ctx.loader.load(path)
    # YAML loader returns mapping proxies; convert to plain dict for edits.
    return yaml.safe_load(yaml.safe_dump(data))  # type: ignore[no-any-return]


@click.command(name="config")
@click.option(
    "--config",
    "config_path",
    type=click.Path(path_type=Path),
    help="Path to harness configuration file.",
)
@click.option("--show", "show_only", is_flag=True, help="Display current compute and scaling settings.")
@click.option(
    "--compute-type",
    type=click.Choice(["consumption", "dedicated"], case_sensitive=False),
    help="Set the compute tier for Azure Container Apps.",
)
@click.option(
    "--workload-profile",
    type=str,
    help="Set the workload profile name when using dedicated compute.",
)
@click.option("--min-replicas", type=int, help="Minimum replica count.")
@click.option("--max-replicas", type=int, help="Maximum replica count.")
@click.option("--cpu", type=str, help="CPU allocation per replica (e.g. 0.5).")
@click.option("--memory", type=str, help="Memory allocation per replica (e.g. 1Gi).")
@click.option(
    "--http-concurrency",
    type=int,
    help="Set HTTP concurrent request threshold for the default scaling rule.",
)
@click.pass_obj
def config_command(
    ctx: CLIContext,
    config_path: Optional[Path],
    show_only: bool,
    compute_type: Optional[str],
    workload_profile: Optional[str],
    min_replicas: Optional[int],
    max_replicas: Optional[int],
    cpu: Optional[str],
    memory: Optional[str],
    http_concurrency: Optional[int],
) -> None:
    """Inspect or modify deployment compute and scaling configuration."""

    ctx.apply_config(config_path)
    active_config_path = _require_config_path(ctx)
    config_data = _load_mutable(ctx, active_config_path)

    deployment = config_data.setdefault("deployment", {}).setdefault("container_apps", {})
    scaling = deployment.setdefault("scaling", {})
    resources = deployment.setdefault("resources", {})

    updated = False

    if show_only:
        click.echo("Current compute and scaling configuration:")
        click.echo(yaml.safe_dump(deployment, sort_keys=False))
        ctx.reload()
        return

    if compute_type:
        deployment["compute_type"] = compute_type.lower()
        updated = True
    if workload_profile:
        deployment["workload_profile"] = workload_profile
        updated = True
    if min_replicas is not None:
        if min_replicas < 0:
            raise click.ClickException("min-replicas must be >= 0")
        scaling["min_replicas"] = min_replicas
        updated = True
    if max_replicas is not None:
        if max_replicas < 1:
            raise click.ClickException("max-replicas must be >= 1")
        scaling["max_replicas"] = max_replicas
        updated = True
    if cpu:
        resources["cpu"] = str(cpu)
        updated = True
    if memory:
        resources["memory"] = str(memory)
        updated = True
    if http_concurrency is not None:
        rules = scaling.setdefault("rules", [])
        rule = next((item for item in rules if item.get("type") == "http"), None)
        if not rule:
            rule = {
                "name": "http-auto",
                "type": "http",
                "metadata": {},
            }
            rules.append(rule)
        rule.setdefault("metadata", {})["concurrentRequests"] = str(http_concurrency)
        updated = True

    if not updated:
        raise click.ClickException("No updates specified. Use --show or provide an option to change.")

    ctx.loader.validate(config_data)
    active_config_path.write_text(
        yaml.safe_dump(config_data, sort_keys=False),
        encoding="utf-8",
    )
    ctx.reload()
    click.echo(f"Configuration updated at {active_config_path}")