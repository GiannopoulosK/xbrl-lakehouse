from typing import Any

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.silver.schemas import (
    CanonicalMetric,
    MetricMapping,
    MetricMappingRow,
    PeriodType,
)


def row(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "mapping_id": "revenue:us-gaap:Revenues",
        "taxonomy": "us-gaap",
        "concept": "Revenues",
        "canonical_metric": "revenue",
        "entity_scope": "",
        "period_type": "duration",
        "unit_type": "monetary",
        "sign_multiplier": "1",
        "priority": "1",
        "mapping_confidence": "high",
        "mapping_rationale": "Total revenues line.",
        "valid_from_year": "",
        "valid_to_year": "",
        "mapping_version": "1",
    }
    values.update(overrides)
    return values


def test_the_shipped_mapping_covers_every_metric() -> None:
    mapping = MetricMapping.load()

    assert mapping.version == 1
    assert {r.canonical_metric for r in mapping.rows} == set(CanonicalMetric)
    assert {r.taxonomy for r in mapping.rows} == {"us-gaap"}
    # ProfitLoss includes non-controlling interests: deliberately not net income.
    assert "ProfitLoss" not in {r.concept for r in mapping.rows}


def test_csv_cells_are_read_as_their_types() -> None:
    parsed = MetricMappingRow.model_validate(row(sign_multiplier="-1"))

    assert parsed.entity_scope is None
    assert parsed.valid_to_year is None
    assert parsed.sign_multiplier == -1
    assert parsed.priority == 1


def test_metric_period_types() -> None:
    assert CanonicalMetric.REVENUE.period_type is PeriodType.DURATION
    assert CanonicalMetric.TOTAL_ASSETS.period_type is PeriodType.INSTANT


@pytest.mark.parametrize(
    "overrides",
    [
        {"mapping_id": "revenue:us-gaap:Sales"},
        {"period_type": "instant"},
        {"sign_multiplier": "2"},
        {"priority": "0"},
        {"canonical_metric": "ebitda"},
        {
            "mapping_id": "revenue:ext:Revenues",
            "taxonomy": "ext",
        },
        {"valid_from_year": "2020", "valid_to_year": "2019"},
    ],
)
def test_inconsistent_rows_are_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        MetricMappingRow.model_validate(row(**overrides))


def test_an_extension_concept_is_mapped_for_one_entity() -> None:
    parsed = MetricMappingRow.model_validate(
        row(
            mapping_id="revenue:ext:Revenues:0000320193",
            taxonomy="ext",
            entity_scope="0000320193",
            mapping_confidence="low",
        )
    )

    assert parsed.entity_scope == "0000320193"


def test_two_rows_at_one_priority_or_two_versions_are_refused() -> None:
    other = row(mapping_id="revenue:us-gaap:SalesRevenueNet", concept="SalesRevenueNet")
    with pytest.raises(ValidationError, match="priority"):
        MetricMapping.model_validate({"rows": [row(), other]})
    with pytest.raises(ValidationError, match="version"):
        MetricMapping.model_validate(
            {"rows": [row(), {**other, "priority": "2", "mapping_version": "2"}]}
        )


def test_a_company_specific_row_may_share_a_priority_with_a_global_row() -> None:
    """The company's rows replace the global ones of their metric (ADR 8), so
    their priorities are only compared with each other."""
    exxon = "0000034088"
    scoped = row(
        mapping_id=f"revenue:us-gaap:RevenueFromContractWithCustomer:{exxon}",
        concept="RevenueFromContractWithCustomer",
        entity_scope=exxon,
    )

    mapping = MetricMapping.model_validate({"rows": [row(), scoped]})

    assert [r.priority for r in mapping.rows] == [1, 1]
