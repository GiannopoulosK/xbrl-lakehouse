import re

import pytest

from xbrl_lakehouse.silver.tables import ENTITIES, FACTS, FILINGS, SilverTable

COLUMNS = [
    "entity_id",
    "accession_number",
    "form_type",
    "amends_accession",
    "source_file_path",
    "file_sha256",
    "ingest_run_id",
    "pipeline_version",
    "updated_at",
]


@pytest.mark.parametrize("table", [FILINGS, ENTITIES, FACTS])
def test_ddl_is_a_create_if_not_exists_with_a_placeholder(table: SilverTable) -> None:
    ddl = table.ddl

    assert "CREATE TABLE IF NOT EXISTS {table} (" in ddl
    assert "USING DELTA" in ddl


@pytest.mark.parametrize("table", [FILINGS, ENTITIES, FACTS])
def test_ddl_declares_provenance_and_non_null_keys(table: SilverTable) -> None:
    lines = {
        match[1]: line
        for line in table.ddl.splitlines()
        if (match := re.match(r"\s+(\w+)\s+[A-Z]", line))
    }

    assert set(SilverTable.PROVENANCE) <= set(lines)
    assert table.key[0] == "pipeline_version"
    assert all("NOT NULL" in lines[column] for column in table.key)


def test_merge_updates_only_newer_changed_rows_and_keeps_derived_columns() -> None:
    sql = FILINGS.merge_statement(
        full_name="cat.silver.filings", source="batch", columns=COLUMNS
    )

    assert "ON t.`pipeline_version` = s.`pipeline_version` AND t.`entity_id`" in sql
    assert "WHEN MATCHED AND s.ingest_run_id > t.ingest_run_id AND NOT (" in sql
    assert "NOT (t.`form_type` <=> s.`form_type`)" in sql
    # Provenance alone is not a change; amends_accession is set by another step.
    assert "t.`ingest_run_id` <=> s.`ingest_run_id`" not in sql
    assert "amends_accession" not in sql
    assert (
        "INSERT (`entity_id`, `accession_number`, `form_type`, `source_file_path`"
        in sql
    )


def test_data_columns_leave_out_keys_provenance_and_derived() -> None:
    assert FILINGS.data_columns(columns=COLUMNS) == ["form_type"]
    assert "amends_accession" not in FILINGS.written_columns(columns=COLUMNS)


def test_insert_only_merge_never_updates() -> None:
    sql = FACTS.merge_statement(
        full_name="cat.silver.facts", source="batch", columns=["fact_key", "value"]
    )

    assert "WHEN MATCHED" not in sql
    assert "WHEN NOT MATCHED\n  THEN INSERT (`fact_key`, `value`)" in sql
    assert "ON t.`pipeline_version` = s.`pipeline_version` AND t.`fact_key`" in sql
