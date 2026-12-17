import logging
from pathlib import Path

import pytest

from xbrl_lakehouse.ingest.cli import IngestCli
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.ecb.errors import EcbNoDataError
from xbrl_lakehouse.integrations.ecb.schemas import EcbDocument
from xbrl_lakehouse.integrations.ecb.settings import EcbSettings
from xbrl_lakehouse.integrations.sec.errors import (
    SecAccessDeniedError,
    SecError,
    SecNotFoundError,
)
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.settings import SecSettings


def test_parser_reads_edgar_options() -> None:
    args = IngestCli.build_parser().parse_args(
        ["edgar", "--cik", "320193", "--cik", "34088", "--local-dir", "out"]
    )

    assert args.source == "edgar"
    assert args.cik == [320193, 34088]
    assert args.local_dir == Path("out")


def test_parser_reads_esef_options() -> None:
    args = IngestCli.build_parser().parse_args(
        ["esef", "--lei", "2138001CNF45JP5XZK38", "--local-dir", "out", "-v"]
    )

    assert args.source == "esef"
    assert args.lei == ["2138001CNF45JP5XZK38"]
    assert args.local_dir == Path("out")
    assert args.verbose


def test_unknown_lei_is_refused_before_any_download(tmp_path: Path) -> None:
    config = tmp_path / "universe.toml"
    config.write_text(
        'fiscal_years = [2025]\n[[companies]]\nsource = "esef"\n'
        'lei = "2138001CNF45JP5XZK38"\nticker = "KNEBV"\nname = "KONE Oyj"\n'
        'country = "FI"\nfiscal_year_end = "12-31"\n'
    )

    assert (
        IngestCli.main(
            argv=[
                "esef",
                "--config",
                str(config),
                "--lei",
                "529900S21EQ1BO4ESM68",
                "--local-dir",
                str(tmp_path / "landing"),
            ]
        )
        == IngestCli.BAD_ARGUMENTS
    )
    assert not (tmp_path / "landing").exists()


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
            argv=[
                "edgar",
                "--config",
                str(config),
                "--cik",
                "2",
                "--local-dir",
                str(tmp_path),
            ]
        )
        == IngestCli.BAD_ARGUMENTS
    )


class StubSecClient:
    """Stands in for SecClient: serves one document per URL kind, or raises."""

    def __init__(self, *, error: SecError | None = None) -> None:
        self.error = error

    def __call__(self, settings: SecSettings) -> "StubSecClient":
        return self

    def __enter__(self) -> "StubSecClient":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_submissions(self, *, cik: int) -> SecDocument:
        return self._get(url=f"https://sec.test/submissions/{cik}", content=SUBMISSIONS)

    def get_submissions_history_file(self, *, name: str) -> SecDocument:
        raise AssertionError("no history files listed")

    def get_company_facts(self, *, cik: int) -> SecDocument:
        return self._get(url=f"https://sec.test/companyfacts/{cik}", content=b"{}")

    def _get(self, *, url: str, content: bytes) -> SecDocument:
        if self.error is not None and "companyfacts" in url:
            self.error.url = url
            raise self.error
        return SecDocument(url=url, content=content, last_modified=None)


SUBMISSIONS = b'{"cik": "0000000001", "filings": {"recent": {}, "files": []}}'
UNIVERSE = (
    'fiscal_years = [2025]\n[[companies]]\nsource = "edgar"\ncik = 1\n'
    'ticker = "A"\nname = "A"\n'
)


def run_cli(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sec: StubSecClient
) -> int:
    monkeypatch.setenv("SEC_USER_AGENT", "xbrl-lakehouse-tests tests@example.com")
    monkeypatch.setattr("xbrl_lakehouse.ingest.cli.SecClient", sec)
    config = tmp_path / "universe.toml"
    config.write_text(UNIVERSE)
    landing = tmp_path / "landing"
    return IngestCli.main(
        argv=["edgar", "--config", str(config), "--local-dir", str(landing)]
    )


def manifest_statuses(*, tmp_path: Path) -> list[str]:
    storage = LocalStorage(root=tmp_path / "landing")
    store = ManifestStore(storage=storage)
    return [
        r.status
        for path in storage.list_files(prefix="manifests")
        for r in store.read(path=path)
    ]


def test_a_clean_run_exits_0(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert (
        run_cli(tmp_path=tmp_path, monkeypatch=monkeypatch, sec=StubSecClient())
        == IngestCli.OK
    )
    assert manifest_statuses(tmp_path=tmp_path) == ["uploaded", "uploaded"]


def test_a_failed_download_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sec = StubSecClient(error=SecNotFoundError(message="gone"))

    assert (
        run_cli(tmp_path=tmp_path, monkeypatch=monkeypatch, sec=sec)
        == IngestCli.SOME_FILES_FAILED
    )
    assert manifest_statuses(tmp_path=tmp_path) == ["uploaded", "failed"]


def test_a_403_exits_3_with_a_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    sec = StubSecClient(error=SecAccessDeniedError(message="403"))

    assert (
        run_cli(tmp_path=tmp_path, monkeypatch=monkeypatch, sec=sec)
        == IngestCli.RUN_STOPPED
    )
    assert manifest_statuses(tmp_path=tmp_path) == ["uploaded", "failed"]
    summary = caplog.records[-1].getMessage()
    assert (
        "stopped: 1 uploaded, 0 unchanged, 0 skipped, 1 failed. Manifest: " in summary
    )
    assert "manifests/" in summary


def test_a_landing_root_outside_a_volume_is_refused() -> None:
    with pytest.raises(SystemExit):
        IngestCli.build_parser().parse_args(["edgar", "--landing-root", "/tmp/x"])


def test_a_missing_universe_file_is_a_clear_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    missing = tmp_path / "nowhere.toml"

    code = IngestCli.main(
        argv=["edgar", "--config", str(missing), "--local-dir", str(tmp_path)]
    )

    assert code == IngestCli.BAD_ARGUMENTS
    assert "nowhere.toml not found" in caplog.text


def test_abbreviated_flags_are_refused() -> None:
    with pytest.raises(SystemExit):
        IngestCli.build_parser().parse_args(["edgar", "--local", "out"])


class StubEcbClient:
    """Stands in for EcbClient: rates for 2025 only."""

    def __call__(self, settings: EcbSettings) -> "StubEcbClient":
        return self

    def __enter__(self) -> "StubEcbClient":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def year_url(self, *, year: int) -> str:
        return f"https://ecb.test/{year}"

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None:
        if year != 2025:
            raise EcbNoDataError(message="no rates", url=self.year_url(year=year))
        return EcbDocument(
            url=self.year_url(year=year), content=b"KEY\n", last_modified=None
        )


def test_the_ecb_source_lands_one_file_per_year(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ECB_FIRST_YEAR", "2024")
    monkeypatch.setattr("xbrl_lakehouse.ingest.cli.EcbClient", StubEcbClient())
    config = tmp_path / "universe.toml"
    config.write_text(UNIVERSE)

    status = IngestCli.main(
        argv=["ecb", "--config", str(config), "--local-dir", str(tmp_path / "landing")]
    )

    assert status == IngestCli.OK
    assert manifest_statuses(tmp_path=tmp_path) == ["uploaded"]
    files = LocalStorage(root=tmp_path / "landing").list_files(prefix="ecb")
    assert [f.rsplit("/", 1)[1] for f in files] == ["exr_2025.csv"]


def test_sigterm_stops_the_run_like_an_error() -> None:
    """SystemExit reaches the services' handler, which writes the manifest."""
    with pytest.raises(SystemExit) as stopped:
        IngestCli.terminate(15, None)

    assert stopped.value.code == 143


@pytest.mark.parametrize("limit", ["0", "-1", "ten"])
def test_a_limit_is_a_positive_number(limit: str) -> None:
    with pytest.raises(SystemExit):
        IngestCli.build_parser().parse_args(["edgar", f"--limit={limit}"])


def test_a_limit_and_a_list_of_companies_are_exclusive() -> None:
    with pytest.raises(SystemExit):
        IngestCli.build_parser().parse_args(["edgar", "--limit", "5", "--cik", "1"])
