import pytest

from xbrl_lakehouse.quality.tables import DQ_RESULTS
from xbrl_lakehouse.silver.cli import MetricsCli, SilverCli
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.tables import METRIC_VALUES

ARGS = [
    "--stream",
    "companyfacts",
    "--catalog",
    "xbrl_lakehouse",
    "--bronze-schema",
    "bronze",
    "--silver-schema",
    "silver",
    "--checkpoint-root",
    "/Volumes/xbrl_lakehouse/ops/checkpoints",
]


def test_parse_args() -> None:
    stream, config = SilverCli.parse_args(argv=ARGS)

    assert stream is SilverStream.COMPANYFACTS
    assert (
        config.bronze_table(stream=stream) == "xbrl_lakehouse.bronze.edgar_companyfacts"
    )
    assert config.pipeline_version == 1


def test_unknown_streams_are_refused() -> None:
    with pytest.raises(SystemExit):
        SilverCli.parse_args(argv=["--stream", "facts", *ARGS[2:]])


def test_every_location_is_required() -> None:
    with pytest.raises(SystemExit):
        SilverCli.parse_args(argv=ARGS[:-2])


def test_metrics_args() -> None:
    config = MetricsCli.parse_args(
        argv=[
            "--catalog",
            "xbrl_lakehouse",
            "--silver-schema",
            "silver",
            "--ops-schema",
            "ops",
            "--run-id",
            "123",
        ]
    )

    assert config.table(table=METRIC_VALUES) == "xbrl_lakehouse.silver.metric_values"
    assert config.ops_table(table=DQ_RESULTS) == "xbrl_lakehouse.ops.dq_results"
    assert config.run_id == "123"
