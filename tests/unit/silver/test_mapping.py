import hashlib
from typing import Any

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.common.schemas import (
    CanonicalMetric,
    PeriodType,
)
from xbrl_lakehouse.silver.schemas import (
    MetricMapping,
    MetricMappingRow,
)


def row(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "mapping_id": "revenue:us-gaap:Revenues",
        "taxonomy": "us-gaap",
        "concept": "Revenues",
        "dimensions": "",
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

    for taxonomy in ("us-gaap", "ifrs-full"):
        covered = {
            r.canonical_metric
            for r in mapping.rows
            if r.taxonomy == taxonomy and r.entity_scope is None
        }
        assert covered == set(CanonicalMetric), taxonomy
    assert {r.taxonomy for r in mapping.rows} == {"us-gaap", "ifrs-full", "ext"}
    # ProfitLoss includes non-controlling interests: deliberately not net income,
    # except for a reviewed company without any (Novo Nordisk).
    assert all(
        r.entity_scope is not None for r in mapping.rows if r.concept == "ProfitLoss"
    )


# SHA-256 of metric_mapping.csv as released under each mapping_version. The metrics
# task replaces the stored rows of the CSV's version, so an edit without a bump
# would silently rewrite that version in silver.metric_mapping (ADR 8).
RELEASED_MAPPINGS = {
    1: "65b088f75490442e627cd6a84c41cac07f4826b22390ae749ed0e0c4bac23ff6",
    2: "cee28c8ae8cb8df3ea5dec3f9e8f9287e7de285d5d309857e2853d3e669d0787",
    3: "7900eac458594b06851945a8a0d80f484a584715ff79036b52f7c6d0cec63ded",
    4: "aa6661b8021934d3b8d80734ffe3db93c243886143c5128c54082a62981e5d94",
    5: "c950431dcc3f514b4a62a483b33a8eb6de889784e64669d51f7c1e548ddd03a8",
    6: "84546da59684d0773378697bddad1b450a4646fc74817662f9e72fac38a0ca00",
    7: "cd72a75ec4cb197cffef88bbd7182ac760c1e3f170da41065c10c517c68b5e44",
}


def test_a_mapping_change_bumps_the_version() -> None:
    version = MetricMapping.load().version
    digest = hashlib.sha256(MetricMapping.path().read_bytes()).hexdigest()

    assert version not in RELEASED_MAPPINGS or RELEASED_MAPPINGS[version] == digest, (
        f"metric_mapping.csv changed but mapping_version is still {version}: "
        f"increase it on every row"
    )
    assert version in RELEASED_MAPPINGS, (
        f"new mapping_version {version}: add {version}: {digest!r} to RELEASED_MAPPINGS"
    )
    assert version == max(RELEASED_MAPPINGS), "mapping_version went backwards"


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
        # A dimension member: only for one entity, at low confidence, in the ID.
        {
            "mapping_id": "revenue:us-gaap:Revenues:ProductOrService=Sales",
            "dimensions": "ProductOrService=Sales",
            "mapping_confidence": "low",
        },
        {
            "mapping_id": "revenue:us-gaap:Revenues:0000034088:ProductOrService=Sales",
            "dimensions": "ProductOrService=Sales",
            "entity_scope": "0000034088",
        },
        {
            "mapping_id": "revenue:us-gaap:Revenues:0000034088",
            "dimensions": "ProductOrService=Sales",
            "entity_scope": "0000034088",
            "mapping_confidence": "low",
        },
        {
            "mapping_id": "revenue:us-gaap:Revenues:0000034088:ProductOrService",
            "dimensions": "ProductOrService",
            "entity_scope": "0000034088",
            "mapping_confidence": "low",
        },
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


def test_a_dimension_member_is_mapped_for_one_entity_at_low_confidence() -> None:
    dimensions = "ProductOrService=SalesAndOtherOperatingRevenue"
    parsed = MetricMappingRow.model_validate(
        row(
            mapping_id=f"revenue:us-gaap:Revenues:0000034088:{dimensions}",
            dimensions=dimensions,
            entity_scope="0000034088",
            mapping_confidence="low",
        )
    )

    assert parsed.dimensions == dimensions
    assert MetricMappingRow.model_validate(row(dimensions="")).dimensions is None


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


def test_a_company_row_may_be_scoped_to_an_lei() -> None:
    lei = "724500K5PTPSST86UQ23"

    parsed = MetricMappingRow.model_validate(
        row(
            mapping_id=f"revenue:ext:RevenueLessExciseTaxExpense:{lei}",
            taxonomy="ext",
            concept="RevenueLessExciseTaxExpense",
            entity_scope=lei,
            mapping_confidence="low",
        )
    )

    assert parsed.entity_scope == lei


@pytest.mark.parametrize(
    "scope", ["320193", "724500k5ptpsst86uq23", "724500K5PTPSST86UQ2X"]
)
def test_an_entity_scope_must_be_a_cik_or_an_lei(scope: str) -> None:
    with pytest.raises(ValidationError):
        MetricMappingRow.model_validate(
            row(mapping_id=f"revenue:us-gaap:Revenues:{scope}", entity_scope=scope)
        )
