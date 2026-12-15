import pytest

from xbrl_lakehouse.bronze.cli import BronzeCli

ARGS = [
    "--catalog",
    "xbrl_lakehouse",
    "--bronze-schema",
    "bronze",
    "--ops-schema",
    "ops",
    "--landing-root",
    "/Volumes/xbrl_lakehouse/landing/raw_files",
    "--checkpoint-root",
    "/Volumes/xbrl_lakehouse/ops/checkpoints",
    "--run-id",
    "123",
]


def test_parse_config() -> None:
    config = BronzeCli.parse_config(argv=ARGS)

    assert config.companyfacts.table == "xbrl_lakehouse.bronze.edgar_companyfacts"
    assert config.landing_root == "/Volumes/xbrl_lakehouse/landing/raw_files"
    assert config.run_id == "123"
    assert config.dq_results == "xbrl_lakehouse.ops.dq_results"


def test_every_location_is_required() -> None:
    with pytest.raises(SystemExit):
        BronzeCli.parse_config(argv=ARGS[:-2])


def test_abbreviated_flags_are_refused() -> None:
    args = ["--ops" if a == "--ops-schema" else a for a in ARGS]

    with pytest.raises(SystemExit):
        BronzeCli.parse_config(argv=args)


def test_a_value_the_config_refuses_is_a_usage_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["/tmp/landing" if a.endswith("raw_files") else a for a in ARGS]

    with pytest.raises(SystemExit) as exit_info:
        BronzeCli.parse_config(argv=args)

    assert exit_info.value.code == 2
    assert "--landing-root: " in capsys.readouterr().err
