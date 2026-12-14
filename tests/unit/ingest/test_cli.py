from pathlib import Path

import pytest

from xbrl_lakehouse.ingest.cli import IngestCli


def test_parser_reads_edgar_options() -> None:
    args = IngestCli.build_parser().parse_args(
        ["edgar", "--cik", "320193", "--cik", "34088", "--local-dir", "out"]
    )

    assert args.source == "edgar"
    assert args.cik == [320193, 34088]
    assert args.local_dir == Path("out")


def test_local_dir_and_landing_root_are_exclusive() -> None:
    with pytest.raises(SystemExit):
        IngestCli.build_parser().parse_args(
            ["edgar", "--local-dir", "out", "--landing-root", "/Volumes/x"]
        )


def test_unknown_cik_is_refused_before_any_download(tmp_path: Path) -> None:
    config = tmp_path / "universe.toml"
    config.write_text(
        'fiscal_years = [2025]\n[[companies]]\nsource = "edgar"\ncik = 1\nticker = "A"\nname = "A"\n'
    )

    assert (
        IngestCli.main(
            [
                "edgar",
                "--config",
                str(config),
                "--cik",
                "2",
                "--local-dir",
                str(tmp_path),
            ]
        )
        == 2
    )
