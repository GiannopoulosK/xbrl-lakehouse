import hashlib
import logging
import re
import zipfile
from collections.abc import Collection, Iterator
from datetime import date

from pyspark.sql import SparkSession, functions as sf

from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.tables import EDGAR_FSDS
from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EdgarDataset, Source
from xbrl_lakehouse.ingest.schemas import FileStatus

logger = logging.getLogger(__name__)

# One bronze.edgar_fsds row, before loaded_at: file_path, quarter, ingest_date,
# ingest_run_id, sha256, member, line_number, line.
FsdsRow = tuple[str, str | None, date | None, str | None, str, str, int, str | None]


class FinancialStatementsLoader:
    """Loads landed Financial Statement Data Sets quarters into bronze.edgar_fsds
    (ADR 12).

    A quarter ZIP holds every filer's submissions of the quarter, millions of
    lines; Bronze keeps the lines of the companies the pipeline ingests, unchanged,
    and each file's header. Auto Loader cannot read inside a ZIP, so this is a
    batch step after the streams: each uploaded quarter in the manifest that
    Bronze does not have yet is read on the driver and appended in one write, so
    a quarter is either loaded whole or not at all.
    """

    # Read in this order: sub.txt names the submissions the other files are
    # filtered on.
    MEMBERS = ("sub.txt", "num.txt", "pre.txt", "tag.txt")
    # The column holding a member's submission: its accession number (adsh), or
    # for tag.txt the version, which is the adsh for a custom tag. A standard
    # tag's rows (version us-gaap/2024) are left out: the taxonomy defines them.
    SUBMISSION_COLUMN = {
        "sub.txt": "adsh",
        "num.txt": "adsh",
        "pre.txt": "adsh",
        "tag.txt": "version",
    }
    PATH_PATTERN = LandingLayout.file_pattern(
        source=Source.EDGAR, datasets=[EdgarDataset.FSDS], extension="zip"
    )
    SCHEMA = (
        "file_path string, quarter string, ingest_date date, ingest_run_id string,"
        " sha256 string, member string, line_number int, line string"
    )
    CHUNK_BYTES = 1 << 20

    def __init__(self, *, spark: SparkSession, config: BronzeConfig) -> None:
        self._spark = spark
        self._config = config

    @staticmethod
    def decode(*, line: bytes) -> str | None:
        try:
            return line.decode("utf-8")
        except UnicodeDecodeError:
            return None

    @staticmethod
    def lines(
        *, archive: zipfile.ZipFile, ciks: Collection[int]
    ) -> Iterator[tuple[str, int, str | None]]:
        """(member, line number, line) for each member's header and every line of
        a submission by one of the CIKs. Lines are read as a stream, never whole."""
        submissions: set[bytes] = set()
        for member in FinancialStatementsLoader.MEMBERS:
            with archive.open(member) as file:
                header = next(file, b"").rstrip(b"\r\n")
                yield member, 1, FinancialStatementsLoader.decode(line=header)
                columns = header.split(b"\t")
                key = columns.index(
                    FinancialStatementsLoader.SUBMISSION_COLUMN[member].encode()
                )
                cik = columns.index(b"cik") if member == "sub.txt" else -1
                for number, raw in enumerate(file, start=2):
                    line = raw.rstrip(b"\r\n")
                    fields = line.split(b"\t", max(key, cik) + 1)
                    if len(fields) <= max(key, cik):
                        continue
                    if member == "sub.txt":
                        if not (fields[cik].isdigit() and int(fields[cik]) in ciks):
                            continue
                        submissions.add(fields[key])
                    elif fields[key] not in submissions:
                        continue
                    yield member, number, FinancialStatementsLoader.decode(line=line)

    @staticmethod
    def sha256(*, path: str) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as file:
            while chunk := file.read(FinancialStatementsLoader.CHUNK_BYTES):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def rows(*, path: str, ciks: Collection[int]) -> list[FsdsRow]:
        """The bronze.edgar_fsds rows of one landed quarter ZIP. Path parts that
        do not follow the landing layout are null."""
        match = re.search(FinancialStatementsLoader.PATH_PATTERN, path)

        def part(*, group: int) -> str | None:
            return match.group(group) if match else None

        ingest_date = part(group=LandingLayout.INGEST_DATE_GROUP)
        quarter = part(group=LandingLayout.NAME_GROUP)
        run_id = part(group=LandingLayout.RUN_ID_GROUP)
        sha256 = FinancialStatementsLoader.sha256(path=path)
        with zipfile.ZipFile(path) as archive:
            return [
                (
                    path,
                    quarter,
                    date.fromisoformat(ingest_date) if ingest_date else None,
                    run_id,
                    sha256,
                    member,
                    number,
                    line,
                )
                for member, number, line in FinancialStatementsLoader.lines(
                    archive=archive, ciks=ciks
                )
            ]

    def pending(self) -> tuple[list[str], set[int]]:
        """The uploaded quarter ZIPs Bronze does not have yet, and the CIKs of the
        companies the downloader fetched submissions or Company Facts for."""
        manifest = self._spark.table(self._config.manifest.table)
        uploads = manifest.where(
            (sf.col("dataset") == EdgarDataset.FSDS.value)
            & (sf.col("status") == FileStatus.UPLOADED.value)
            & sf.col("path").isNotNull()
        ).select("path")
        loaded = self._spark.table(self._config.fsds_table).select(
            sf.col("file_path").alias("path")
        )
        paths = sorted(
            {r.path for r in uploads.join(loaded, "path", "left_anti").collect()}
        )
        companies = (
            manifest.where(
                sf.col("dataset").isin(
                    EdgarDataset.SUBMISSIONS.value, EdgarDataset.COMPANYFACTS.value
                )
            )
            .select("entity_id")
            .distinct()
            .collect()
        )
        ciks = {int(r.entity_id) for r in companies if (r.entity_id or "").isdigit()}
        return paths, ciks

    def load(self) -> int:
        """Append the lines of every pending quarter; returns the rows appended."""
        table = self._config.fsds_table
        EDGAR_FSDS.create(spark=self._spark, full_name=table)
        paths, ciks = self.pending()
        total = 0
        for path in paths:
            rows = self.rows(path=path, ciks=ciks)
            self._spark.createDataFrame(rows, self.SCHEMA).withColumn(
                "loaded_at", sf.current_timestamp()
            ).write.mode("append").saveAsTable(table)
            total += len(rows)
            logger.info("%s: %d lines -> %s", path, len(rows), table)
        return total
