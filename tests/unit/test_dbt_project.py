import csv
import re
from pathlib import Path

import yaml

from xbrl_lakehouse.common.schemas import (
    DEFAULT_UNIVERSE_PATH,
    CanonicalMetric,
    EdgarCompany,
    Universe,
)
from xbrl_lakehouse.integrations.sec.service import SecService
from xbrl_lakehouse.silver.schemas import (
    SilverConfig,
)

ROOT = Path(__file__).resolve().parents[2]
DBT = ROOT / "dbt"


def test_metric_seed_matches_the_canonical_metrics() -> None:
    with (DBT / "seeds" / "dim_metric.csv").open(encoding="utf-8") as file:
        seed = {row["metric"]: row["period_type"] for row in csv.DictReader(file)}

    assert seed == {m.value: m.period_type.value for m in CanonicalMetric}


def test_companies_seed_matches_the_universe() -> None:
    """Gold takes names, tickers, countries and fiscal-year naming from the seed;
    the universe is where they are stated (ADR 17, ADR 19). `make seeds` writes it."""
    with (DBT / "seeds" / "companies.csv").open(encoding="utf-8") as file:
        seed = list(csv.DictReader(file))
    universe = Universe.load(path=ROOT / DEFAULT_UNIVERSE_PATH)

    assert seed == [
        {
            "entity_id": SecService.format_cik(cik=c.cik)
            if isinstance(c, EdgarCompany)
            else c.lei,
            "ticker": c.ticker,
            "name": c.name,
            "country": "US" if isinstance(c, EdgarCompany) else c.country,
            "fiscal_year_named_by": c.fiscal_year_named_by.value,
        }
        for c in universe.companies
    ]


def test_only_staging_reads_silver_and_filters_the_version() -> None:
    """One filter per Silver table: a model that reads Silver directly could mix
    pipeline versions."""
    readers = {
        path.relative_to(DBT).as_posix(): path.read_text(encoding="utf-8")
        for tree in ("models", "tests")
        for path in (DBT / tree).rglob("*.sql")
        if "source(" in path.read_text(encoding="utf-8")
    }

    assert readers
    for path, sql in readers.items():
        assert path.startswith("models/staging/"), path
        # The mapping has no pipeline version.
        if path != "models/staging/stg_metric_mapping.sql":
            assert "where pipeline_version = {{ var('pipeline_version') }}" in sql, path


def test_gold_columns_are_a_contract() -> None:
    """dbt checks the columns against schema.yml on a build; this checks that
    every Gold model is listed and typed, without a warehouse."""
    project = yaml.safe_load((DBT / "dbt_project.yml").read_text(encoding="utf-8"))
    gold = DBT / "models" / "gold"
    models = {
        model["name"]: model["columns"]
        for model in yaml.safe_load((gold / "schema.yml").read_text(encoding="utf-8"))[
            "models"
        ]
    }

    assert project["models"]["xbrl_lakehouse"]["gold"]["+contract"] == {
        "enforced": True
    }
    assert set(models) == {path.stem for path in gold.glob("*.sql")}
    exact_types = (DBT / "tests" / "contract_types.sql").read_text(encoding="utf-8")
    assert set(models) == set(re.findall(r"ref\('(\w+)'\)", exact_types))
    for name, columns in models.items():
        for column in columns:
            assert column.get("data_type"), f"{name}.{column['name']} has no type"
            assert column.get("description"), f"{name}.{column['name']}"


def test_gold_reads_the_pipeline_version_silver_writes() -> None:
    project = yaml.safe_load((DBT / "dbt_project.yml").read_text(encoding="utf-8"))

    assert project["vars"]["pipeline_version"] == SilverConfig.PIPELINE_VERSION


def test_make_and_the_job_run_the_same_dbt() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    local = re.search(r"^DBT := .*$", makefile, flags=re.MULTILINE)
    assert local is not None
    job = yaml.safe_load(
        (ROOT / "resources" / "pipeline.job.yml").read_text(encoding="utf-8")
    )
    environments = job["resources"]["jobs"]["pipeline"]["environments"]
    dbt = next(e for e in environments if e["environment_key"] == "dbt")

    assert sorted(re.findall(r"dbt-[a-z]+==[\w.]+", local[0])) == sorted(
        dbt["spec"]["dependencies"]
    )
