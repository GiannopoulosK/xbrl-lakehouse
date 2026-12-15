import pytest

from xbrl_lakehouse.silver.cli import SilverCli

ARGS = [
    "--catalog",
    "xbrl_lakehouse",
    "--bronze-schema",
    "bronze",
    "--silver-schema",
    "silver",
    "--checkpoint-root",
    "/Volumes/xbrl_lakehouse/ops/checkpoints",
]


def test_parse_config() -> None:
    config = SilverCli.parse_config(ARGS)

    assert config.bronze_submissions == "xbrl_lakehouse.bronze.edgar_submissions"
    assert config.pipeline_version == 1


def test_every_location_is_required() -> None:
    with pytest.raises(SystemExit):
        SilverCli.parse_config(ARGS[:-2])
