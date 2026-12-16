import re
import tomllib
from pathlib import Path
from typing import Any

import yaml

from xbrl_lakehouse.bronze.cli import BronzeCli
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.silver.cli import SilverCli
from xbrl_lakehouse.silver.schemas import SilverStream

ROOT = Path(__file__).resolve().parents[2]


def load_yaml(*, path: Path) -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return document


def variable_defaults() -> dict[str, str]:
    """The bundle variables with a plain default, each resolved."""
    variables = load_yaml(path=ROOT / "databricks.yml")["variables"]
    defaults = {k: v["default"] for k, v in variables.items() if "default" in v}
    for name, value in defaults.items():
        defaults[name] = re.sub(r"\$\{var\.(\w+)\}", lambda m: defaults[m[1]], value)
    return defaults


def task(*, task_key: str) -> dict[str, Any]:
    tasks = load_yaml(path=ROOT / "resources" / "pipeline.job.yml")["resources"][
        "jobs"
    ]["pipeline"]["tasks"]
    found: dict[str, Any] = next(t for t in tasks if t["task_key"] == task_key)
    return found


def resolved_parameters(*, task_key: str) -> list[str]:
    """A wheel task's parameters as the job passes them: variables resolved to
    their defaults, a schema or volume reference to its plain name, job values
    such as {{job.run_id}} to an example."""
    defaults = variable_defaults()

    def resolve(*, value: str) -> str:
        value = re.sub(r"\$\{var\.(\w+)\}", lambda m: defaults[m[1]], value)
        value = re.sub(
            r"\$\{resources\.(?:schemas|volumes)\.(\w+)\.name\}", r"\1", value
        )
        return re.sub(r"\{\{job\.run_id\}\}", "123", value)

    return [
        resolve(value=str(p))
        for p in task(task_key=task_key)["python_wheel_task"]["parameters"]
    ]


def test_jobs_read_the_landing_volume_the_downloader_writes_to() -> None:
    assert (
        variable_defaults()["landing_root"]
        == IngestSettings.model_fields["landing_root"].default
    )


def test_the_bronze_task_runs_the_bronze_cli_with_arguments_it_accepts() -> None:
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    wheel_task = task(task_key="bronze")["python_wheel_task"]

    assert (
        scripts[wheel_task["entry_point"]] == "xbrl_lakehouse.bronze.cli:BronzeCli.main"
    )
    config = BronzeCli.parse_config(argv=resolved_parameters(task_key="bronze"))
    assert config.catalog == "xbrl_lakehouse"
    assert (config.bronze_schema, config.ops_schema) == ("bronze", "ops")
    assert config.landing_root == variable_defaults()["landing_root"]
    assert config.checkpoint_root == "/Volumes/xbrl_lakehouse/ops/checkpoints"
    assert config.run_id == "123"


def test_every_silver_stream_has_a_task_that_gold_waits_for() -> None:
    """Metrics waits for every filing stream; the ECB rates only feed Gold."""
    tasks = load_yaml(path=ROOT / "resources" / "pipeline.job.yml")["resources"][
        "jobs"
    ]["pipeline"]["tasks"]
    streams = {
        t["task_key"]: SilverCli.parse_args(argv=resolved_parameters(task_key=key))
        for t in tasks
        if (key := t["task_key"]).startswith("silver_") and key != "silver_metrics"
    }
    needs = {
        t["task_key"]: [d["task_key"] for d in t.get("depends_on", [])] for t in tasks
    }

    def upstream(*, key: str) -> set[str]:
        return {d for n in needs[key] for d in {n} | upstream(key=n)}

    assert {stream for stream, _ in streams.values()} == set(SilverStream)
    assert set(streams) <= upstream(key="gold")
    filings = {k for k, (stream, _) in streams.items() if stream != SilverStream.ECB}
    assert filings <= upstream(key="silver_metrics")
    for _, config in streams.values():
        assert (config.catalog, config.bronze_schema) == ("xbrl_lakehouse", "bronze")
        assert config.silver_schema == "silver"
