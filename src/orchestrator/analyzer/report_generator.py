"""Generate human-friendly reports from collected metrics."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from jinja2 import Environment, FileSystemLoader, select_autoescape  # type: ignore[import-not-found]

from models.entities import TestConfiguration, TestReport  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.analyzer.report")


class ReportGenerator:
    """Render HTML reports using Jinja2 templates."""

    def __init__(self, *, template_dir: Path = Path("templates/reports")) -> None:
        self.template_dir = template_dir
        self.environment = Environment(  # nosec - templates under project control
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def generate(self, report: TestReport, config: TestConfiguration, output_dir: Path) -> Path:
        if not self.template_dir.exists():
            raise FileNotFoundError(
                f"Report templates missing at {self.template_dir}. Ensure templates are generated before running tests."
            )
        template = self.environment.get_template("performance-report.html")

        context: Dict[str, Any] = {
            "configuration": config,
            "report": report,
        }
        rendered = template.render(context)

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{report.execution_id}.html"
        output_path.write_text(rendered, encoding="utf-8")

        _LOG.info("Report written to %s", output_path)
        return output_path
