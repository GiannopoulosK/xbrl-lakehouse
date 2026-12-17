import csv
import re
from pathlib import Path

import yaml

from xbrl_lakehouse.common.schemas import (
    DEFAULT_UNIVERSE_PATH,
    EdgarCompany,
    FiscalYearNaming,
    Universe,
)
from xbrl_lakehouse.integrations.sec.service import SecService
from xbrl_lakehouse.silver.schemas import CanonicalMetric, SilverConfig

ROOT = Path(__file__).resolve().parents[2]
DBT = ROOT / "dbt"


def test_metric_seed_matches_the_canonical_metrics() -> None:
    with (DBT / "seeds" / "dim_metric.csv").open(encoding="utf-8") as file:
        seed = {row["metric"]: row["period_type"] for row in csv.DictReader(file)}

    assert seed == {m.value: m.period_type.value for m in CanonicalMetric}


def test_fiscal_year_naming_seed_matches_the_universe() -> None:
    """Gold labels fiscal years from the seed; the universe is where a company's
    naming is stated (ADR 17)."""
    with (DBT / "seeds" / "fiscal_year_naming.csv").open(encoding="utf-8") as file:
        seed = {row["entity_id"]: row["named_by"] for row in csv.DictReader(file)}
    universe = Universe.load(path=ROOT / DEFAULT_UNIVERSE_PATH)

    assert seed == {
        (
            SecService.format_cik(cik=c.cik) if isinstance(c, EdgarCompany) else c.lei
        ): c.fiscal_year_named_by.value
        for c in universe.companies
        if c.fiscal_year_named_by != FiscalYearNaming.END
    }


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
