"""CLI command for initializing configuration files."""

from __future__ import annotations

import shutil
from pathlib import Path

import click  # type: ignore[import-not-found]


@click.command(name="init")
@click.option(
    "--output",
    "output_path",
    type=click.Path(path_type=Path),
    default=Path("config.yaml"),
    show_default=True,
    help="Location to write the generated configuration file.",
)
@click.option(
    "--force",
    is_flag=True,
    help="Overwrite the output file if it already exists.",
)
@click.pass_obj
def init_command(ctx, output_path: Path, force: bool) -> None:
    """Seed a new harness configuration from the default template."""

    template_path = Path("templates/default-config.yaml")
    if not template_path.exists():
        raise click.ClickException(
            "Default configuration template is missing. Ensure templates/default-config.yaml exists."
        )

    destination = output_path if output_path.is_absolute() else Path.cwd() / output_path
    if destination.exists() and not force:
        raise click.ClickException(
            f"Destination {destination} already exists. Use --force to overwrite."
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(template_path, destination)

    # Validate the generated file to ensure schema alignment.
    try:
        ctx.loader.load(destination)
    except Exception as exc:  # pragma: no cover - defensive
        destination.unlink(missing_ok=True)
        raise click.ClickException(f"Generated configuration failed validation: {exc}") from exc

    click.echo(f"Configuration written to {destination}")
