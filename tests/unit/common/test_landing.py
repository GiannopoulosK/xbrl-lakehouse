import re
from fnmatch import fnmatch

import pytest

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EdgarDataset, Source

PATTERN = LandingLayout.file_pattern(source=Source.EDGAR, datasets=EdgarDataset)


def test_paths() -> None:
    assert (
        LandingLayout.file_path(
            source="edgar",
            ingest_date="2026-12-14",
            run_id="r1",
            dataset="companyfacts",
            name="a.json",
        )
        == "edgar/2026-12-14/r1/companyfacts_a.json"
    )
    assert LandingLayout.manifest_path(ingest_date="2026-12-14", run_id="r1") == (
        "manifests/2026-12-14/r1.jsonl"
    )
    assert fnmatch(
        LandingLayout.manifest_path(ingest_date="2026-12-14", run_id="r1"),
        LandingLayout.MANIFEST_GLOB,
    )


@pytest.mark.parametrize("dataset", list(EdgarDataset))
def test_a_landed_file_is_found_and_read_back(dataset: EdgarDataset) -> None:
    """What the downloader writes, Bronze's glob finds and its pattern parses."""
    name = "CIK0000104169-submissions-001.json"
    path = LandingLayout.file_path(
        source=Source.EDGAR,
        ingest_date="2026-12-14",
        run_id="run-1",
        dataset=dataset,
        name=name,
    )

    assert fnmatch(path, LandingLayout.file_glob(source=Source.EDGAR, dataset=dataset))
    match = re.search(PATTERN, "/Volumes/c/s/v/" + path)
    assert match is not None
    assert match.group(LandingLayout.INGEST_DATE_GROUP) == "2026-12-14"
    assert match.group(LandingLayout.RUN_ID_GROUP) == "run-1"
    assert match.group(LandingLayout.DATASET_GROUP) == dataset
    assert match.group(LandingLayout.NAME_GROUP) == name.removesuffix(".json")


def test_the_submissions_glob_also_finds_history_files() -> None:
    history = LandingLayout.file_path(
        source=Source.EDGAR,
        ingest_date="2026-12-14",
        run_id="r",
        dataset=EdgarDataset.SUBMISSIONS_HISTORY,
        name="x.json",
    )

    assert fnmatch(
        history,
        LandingLayout.file_glob(source=Source.EDGAR, dataset=EdgarDataset.SUBMISSIONS),
    )
    assert not fnmatch(
        history,
        LandingLayout.file_glob(source=Source.EDGAR, dataset=EdgarDataset.COMPANYFACTS),
    )


@pytest.mark.parametrize(
    "path",
    [
        "/v/edgar/2026-12-14/r/notes_x.json",
        "/v/edgar/14-12-2026/r/companyfacts_x.json",
        "/v/edgar/2026-12-14/companyfacts_x.json",
        "/v/other/2026-12-14/r/companyfacts_x.json",
        "/v/edgar/2026-12-14/r/companyfacts_x.jsonl",
    ],
)
def test_other_paths_do_not_match(path: str) -> None:
    assert re.search(PATTERN, path) is None
