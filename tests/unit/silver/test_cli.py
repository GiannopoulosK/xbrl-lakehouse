import pytest

from xbrl_lakehouse.silver.cli import SilverCli
from xbrl_lakehouse.silver.schemas import SilverStream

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
    stream, config = SilverCli.parse_args(ARGS)

    assert stream is SilverStream.COMPANYFACTS
    assert config.bronze_table(stream) == "xbrl_lakehouse.bronze.edgar_companyfacts"
    assert config.pipeline_version == 1


def test_unknown_streams_are_refused() -> None:
    with pytest.raises(SystemExit):
        SilverCli.parse_args(["--stream", "facts", *ARGS[2:]])


def test_every_location_is_required() -> None:
    with pytest.raises(SystemExit):
        SilverCli.parse_args(ARGS[:-2])
