import json
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    ESEF_FIXTURES,
    FIXTURES,
    ecb_rows,
    edgar_rows,
    esef_rows,
)
from xbrl_lakehouse.bronze.financial_statements import FinancialStatementsLoader
from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EcbDataset, EdgarDataset, EsefDataset, Source
from xbrl_lakehouse.silver.parsers import (
    EsefParser,
    ExchangeRatesParser,
    FactsParser,
    FinancialStatementsParser,
    SubmissionsParser,
)

# Each parser runs on a synthetic file as large as the real ones get. Each takes
# a few seconds here; the limit is far above that, so only a parse that grows
# faster than its input fails, such as an expression of the whole file text
# evaluated again for every row exploded from it: the ESEF facts parse that
# kept the report beside its facts took 63 s on the report below.
LIMIT_SECONDS = 30.0
INGEST_DATE = "2026-12-14"
RUN_ID = "20261214T150000Z-scale1"
APPLE = "CIK0000320193"
KONE = "2138001CNF45JP5XZK38"
KONE_2025 = f"{KONE}-2025-12-31-ESEF-FI-0"


def land(*, root: Path, source: str, dataset: str, name: str, text: str) -> None:
    """Write text where the downloader would land the file."""
    path = root / LandingLayout.file_path(
        source=source,
        ingest_date=INGEST_DATE,
        run_id=RUN_ID,
        dataset=dataset,
        name=name,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def cached(*, frame: DataFrame) -> DataFrame:
    """frame, read once into memory, so the timing below is of the parse only."""
    frame = frame.cache()
    frame.count()
    return frame


def timed_rows(*, frame: DataFrame) -> tuple[int, float]:
    """The number of rows of frame, and the seconds taken to compute every
    column of them: a hash of all the columns keeps Spark from skipping any."""
    start = time.monotonic()
    row = frame.select(
        sf.count(sf.lit(1)).alias("rows"),
        sf.max(sf.xxhash64(*frame.columns)).alias("digest"),
    ).first()
    assert row is not None
    return row["rows"], time.monotonic() - start


def test_a_year_of_every_exchange_rate(spark: SparkSession, tmp_path: Path) -> None:
    """A full year file: about 30 currencies a day, 8,000 lines, 440 KB."""
    currencies = [f"C{i:02d}" for i in range(30)]
    days = [date(2025, 1, 1) + timedelta(days=d) for d in range(365)]
    weekdays = [d for d in days if d.weekday() < 5]
    lines = [
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE"
    ] + [
        f"EXR.D.{c}.EUR.SP00.A,D,{c},EUR,SP00,A,{d.isoformat()},1.{i:04d}"
        for i, c in enumerate(currencies)
        for d in weekdays
    ]
    land(
        root=tmp_path,
        source=Source.ECB,
        dataset=EcbDataset.EXR,
        name="2025.csv",
        text="\r\n".join(lines) + "\r\n",
    )
    bronze = cached(frame=ecb_rows(spark=spark, root=tmp_path))

    rows, seconds = timed_rows(
        frame=ExchangeRatesParser.rates(bronze=bronze, pipeline_version=1)
    )
    bronze.unpersist()

    assert rows == len(currencies) * len(weekdays)
    assert seconds < LIMIT_SECONDS


def filing_arrays(*, count: int, offset: int) -> dict[str, list[Any]]:
    """The filing arrays of a submissions document, count filings long."""
    numbers = range(offset, offset + count)
    return {
        "accessionNumber": [f"0000320193-{n // 100000:02d}-{n:06d}" for n in numbers],
        "filingDate": ["2024-11-01"] * count,
        "reportDate": ["2024-09-28"] * count,
        "acceptanceDateTime": ["2024-11-01T06:01:36.000Z"] * count,
        "act": ["34"] * count,
        "form": ["10-K" if n % 4 == 0 else "8-K" for n in numbers],
        "fileNumber": ["001-36743"] * count,
        "filmNumber": ["241416806"] * count,
        "items": ["2.02,9.01"] * count,
        "core_type": ["10-K"] * count,
        "size": [1250000] * count,
        "isXBRL": [1] * count,
        "isInlineXBRL": [1] * count,
        "primaryDocument": ["aapl-20240928.htm"] * count,
        "primaryDocDescription": ["10-K"] * count,
    }


def test_a_submissions_document_with_history_files(
    spark: SparkSession, tmp_path: Path
) -> None:
    """A filer with 5,000 recent filings and three history files of 5,000: real
    filers have at most a few thousand in each."""
    per_file = 5000
    document = json.loads((FIXTURES / f"submissions_{APPLE}.json").read_text())
    document["filings"]["recent"] = filing_arrays(count=per_file, offset=0)
    document["filings"]["files"] = []
    land(
        root=tmp_path,
        source=Source.EDGAR,
        dataset=EdgarDataset.SUBMISSIONS,
        name=f"{APPLE}.json",
        text=json.dumps(document),
    )
    for n in range(1, 4):
        land(
            root=tmp_path,
            source=Source.EDGAR,
            dataset=EdgarDataset.SUBMISSIONS_HISTORY,
            name=f"{APPLE}-submissions-{n:03d}.json",
            text=json.dumps(filing_arrays(count=per_file, offset=n * per_file)),
        )
    bronze = cached(frame=edgar_rows(spark=spark, root=tmp_path))

    filings, filing_seconds = timed_rows(
        frame=SubmissionsParser.filings(bronze=bronze, pipeline_version=1)
    )
    entities, entity_seconds = timed_rows(
        frame=SubmissionsParser.entities(bronze=bronze, pipeline_version=1)
    )
    bronze.unpersist()

    assert filings == 4 * per_file
    assert entities == 1
    assert filing_seconds < LIMIT_SECONDS
    assert entity_seconds < LIMIT_SECONDS


def test_a_large_company_facts_file(spark: SparkSession, tmp_path: Path) -> None:
    """60,000 facts of 1,000 concepts in about 10 MB: the largest filers have
    files of that size."""
    concepts, per_concept = 1000, 60
    facts = {
        f"Concept{c}": {
            "label": f"Concept {c}",
            "description": "A synthetic concept. " * 10,
            "units": {
                "USD": [
                    {
                        "start": f"{2000 + f // 4}-01-01",
                        "end": f"{2000 + f // 4}-12-31",
                        "val": c * 1000 + f,
                        "accn": f"0000320193-{f % 25:02d}-{c:06d}",
                        "fy": 2000 + f // 4,
                        "fp": "FY",
                        "form": "10-K",
                        "filed": f"{2001 + f // 4}-02-01",
                    }
                    for f in range(per_concept)
                ]
            },
        }
        for c in range(concepts)
    }
    document = {"cik": 320193, "entityName": "Apple Inc.", "facts": {"us-gaap": facts}}
    land(
        root=tmp_path,
        source=Source.EDGAR,
        dataset=EdgarDataset.COMPANYFACTS,
        name=f"{APPLE}.json",
        text=json.dumps(document),
    )
    bronze = cached(frame=edgar_rows(spark=spark, root=tmp_path))

    rows, seconds = timed_rows(
        frame=FactsParser.facts(bronze=bronze, pipeline_version=1)
    )
    bronze.unpersist()

    assert rows == concepts * per_concept
    assert seconds < LIMIT_SECONDS


def test_an_esef_report_with_large_text_blocks(
    spark: SparkSession, tmp_path: Path
) -> None:
    """5,000 numeric facts and 400 text blocks of 50 KB, about 20 MB: the
    largest reports are of that size, most of it the text of their notes."""
    numeric, blocks = 5000, 400
    report = json.loads((ESEF_FIXTURES / f"xbrl_json_{KONE_2025}.json").read_text())
    entity = f"scheme:{KONE}"
    period = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    facts: dict[str, Any] = {
        f"n-{i}": {
            "value": str(i * 1000),
            "decimals": -3,
            "dimensions": {
                "concept": f"ifrs-full:Concept{i}",
                "entity": entity,
                "period": period,
                "unit": "iso4217:EUR",
                **(
                    {"ifrs-full:SegmentsAxis": f"ext:Segment{i % 7}Member"}
                    if i % 2
                    else {}
                ),
            },
        }
        for i in range(numeric)
    }
    facts |= {
        f"t-{i}": {
            "value": "<p>" + "Notes to the financial statements. " * 1400 + "</p>",
            "dimensions": {
                "concept": f"ifrs-full:Disclosure{i}",
                "entity": entity,
                "period": period,
            },
        }
        for i in range(blocks)
    }
    report["facts"] = facts
    land(
        root=tmp_path,
        source=Source.ESEF,
        dataset=EsefDataset.XBRL_JSON,
        name=f"{KONE_2025}.json",
        text=json.dumps(report),
    )
    bronze = cached(frame=esef_rows(spark=spark, root=tmp_path))
    reports = EsefParser.with_index(reports=bronze, index=bronze.limit(0))

    rows, seconds = timed_rows(
        frame=EsefParser.facts(bronze=reports, pipeline_version=1)
    )
    filings, filing_seconds = timed_rows(
        frame=EsefParser.filings(bronze=reports, pipeline_version=1)
    )
    bronze.unpersist()

    assert rows == numeric
    assert filings == 1
    assert seconds < LIMIT_SECONDS
    assert filing_seconds < LIMIT_SECONDS


def test_a_data_sets_quarter_of_many_filers(spark: SparkSession) -> None:
    """A quarter's lines for 200 filings: 100,000 values with dimensions, which
    is more than a universe of 50 companies files in a quarter."""
    filings, per_filing = 200, 500
    path = LandingLayout.file_path(
        source=Source.EDGAR,
        ingest_date=INGEST_DATE,
        run_id=RUN_ID,
        dataset=EdgarDataset.FSDS,
        name="2025q1.zip",
    )
    members = {
        "sub.txt": ["adsh\tcik\tform\tfiled\tfy\tfp"]
        + [
            f"{f:010d}-25-000001\t{f}\t10-K\t20250228\t2024\tFY" for f in range(filings)
        ],
        "tag.txt": ["tag\tversion\ttlabel"]
        + [f"Tag{v}\tus-gaap/2024\tTag {v}" for v in range(per_filing)],
        "num.txt": [
            "adsh\ttag\tversion\tddate\tqtrs\tuom\tsegments\tcoreg\tvalue\tfootnote"
        ]
        + [
            f"{f:010d}-25-000001\tTag{v}\tus-gaap/2024\t20241231\t4\tUSD"
            f"\tSegments=Segment{v % 9};\t\t{v}.0000\t"
            for f in range(filings)
            for v in range(per_filing)
        ],
    }
    bronze = cached(
        frame=spark.createDataFrame(
            [
                (path, "2025q1", date(2026, 12, 14), RUN_ID, "0" * 64, member, n, line)
                for member, lines in members.items()
                for n, line in enumerate(lines, start=1)
            ],
            schema=FinancialStatementsLoader.SCHEMA,
        ).withColumn("loaded_at", sf.current_timestamp())
    )

    rows, seconds = timed_rows(
        frame=FinancialStatementsParser.facts(bronze=bronze, pipeline_version=1)
    )
    bronze.unpersist()

    assert rows == filings * per_filing
    assert seconds < LIMIT_SECONDS
