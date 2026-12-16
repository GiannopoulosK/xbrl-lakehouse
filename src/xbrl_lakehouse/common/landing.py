import re
from collections.abc import Iterable


class LandingLayout:
    """Where files sit in the landing volume (ADR 3). The downloader writes this
    layout and Bronze reads it, so both take the paths, globs and the path pattern
    from here:

        {source}/{ingest_date}/{ingest_run_id}/{dataset}_{name}
        manifests/{ingest_date}/{ingest_run_id}.jsonl

    Paths are relative to the landing root.
    """

    MANIFEST_DIR = "manifests"
    # The entity_id of a file that covers every entity: an ESEF index file.
    ALL_ENTITIES = "all"
    MANIFEST_GLOB = f"{MANIFEST_DIR}/*/*.jsonl"

    @staticmethod
    def file_path(
        *, source: str, ingest_date: str, run_id: str, dataset: str, name: str
    ) -> str:
        return f"{source}/{ingest_date}/{run_id}/{dataset}_{name}"

    @staticmethod
    def manifest_path(*, ingest_date: str, run_id: str) -> str:
        return f"{LandingLayout.MANIFEST_DIR}/{ingest_date}/{run_id}.jsonl"

    @staticmethod
    def file_glob(*, source: str, dataset: str, extension: str = "json") -> str:
        """Every landed file of the dataset. A dataset whose name extends
        another one (submissions_history after submissions) matches it too."""
        return f"{source}/*/*/{dataset}_*.{extension}"

    # Groups of file_pattern, numbered as regexp_extract counts them.
    INGEST_DATE_GROUP = 1
    RUN_ID_GROUP = 2
    DATASET_GROUP = 3
    NAME_GROUP = 4

    @staticmethod
    def file_pattern(
        *, source: str, datasets: Iterable[str], extension: str = "json"
    ) -> str:
        """A regex for the end of a landed file's path. Its groups are the
        ingest date, run ID, dataset and name, in that order (the *_GROUP
        numbers). Plain groups, so Java regex (Spark) and Python read it alike.
        Longer dataset names are tried first, so submissions_history_x is not
        read as submissions_ plus history_x."""
        names = "|".join(re.escape(d) for d in sorted(datasets, key=len, reverse=True))
        return (
            rf"/{re.escape(source)}/(\d{{4}}-\d{{2}}-\d{{2}})"
            rf"/([^/]+)/({names})_([^/]+)\.{re.escape(extension)}$"
        )
