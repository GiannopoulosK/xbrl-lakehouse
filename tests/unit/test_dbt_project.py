import csv
from pathlib import Path

from xbrl_lakehouse.silver.schemas import CanonicalMetric

DBT = Path(__file__).resolve().parents[2] / "dbt"


def test_metric_seed_matches_the_canonical_metrics() -> None:
    with (DBT / "seeds" / "dim_metric.csv").open(encoding="utf-8") as file:
        seed = {row["metric"]: row["period_type"] for row in csv.DictReader(file)}

    assert seed == {m.value: m.period_type.value for m in CanonicalMetric}
