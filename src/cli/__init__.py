"""Command-line interface entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import click  # type: ignore[import-not-found]

from models.config import ConfigLoader, ConfigurationError  # type: ignore[import-not-found]

DEFAULT_SCHEMA_PATH = Path("schemas/config-schema.json")


class CLIContext:
    """Runtime context shared across CLI commands."""

    def __init__(self) -> None:
        self.loader = ConfigLoader(DEFAULT_SCHEMA_PATH)
        self.config_path: Optional[Path] = None
        self.config = None

    def apply_config(self, config_path: Optional[Path]) -> None:
        """Apply a configuration path, loading the file if provided."""

        if config_path is None:
            return

        resolved = config_path if config_path.is_absolute() else Path.cwd() / config_path
        try:
            self.config = self.loader.load(resolved)
        except ConfigurationError as exc:
            raise click.ClickException(str(exc)) from exc

        self.config_path = resolved

    def require_config_path(self) -> Path:
        """Return the active configuration path or raise an error."""

        if self.config_path is None:
            raise click.ClickException("Provide --config when running this command.")

        return self.config_path

    def reload(self) -> None:
        """Reload configuration from the current path, if available."""

        if self.config_path is None:
            return

        try:
            self.config = self.loader.load(self.config_path)
        except ConfigurationError as exc:
            raise click.ClickException(str(exc)) from exc


@click.group()
@click.option(
    "--config",
    "config_path",
    type=click.Path(path_type=Path),
    help="Path to harness configuration file.",
)
@click.pass_context
def cli(ctx: click.Context, config_path: Optional[Path]) -> None:
    """Azure Container Apps performance testing harness."""

    context = ctx.ensure_object(CLIContext)
    context.apply_config(config_path)


from cli.commands.compare import compare_command  # type: ignore[import-not-found]
from cli.commands.config import config_command  # type: ignore[import-not-found]
from cli.commands.init import init_command  # type: ignore[import-not-found]
from cli.commands.report import report_command  # type: ignore[import-not-found]
from cli.commands.run import run_command  # type: ignore[import-not-found]


cli.add_command(init_command)
cli.add_command(config_command)
cli.add_command(compare_command)
cli.add_command(run_command)
cli.add_command(report_command)


def main(prog_name: Optional[str] = "aca-perf") -> None:
    """CLI entry point for console_scripts."""

    if prog_name:
        cli(prog_name=prog_name)
    else:
        cli()


if __name__ == "__main__":  # pragma: no cover
    main()
