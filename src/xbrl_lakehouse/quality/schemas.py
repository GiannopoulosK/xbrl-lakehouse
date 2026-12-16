from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    """hard: the row is quarantined or the value blocked. warning: flagged only."""

    HARD = "hard"
    WARNING = "warning"


class Layer(StrEnum):
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"


class RuleSpec(BaseModel):
    """What a quality rule is: its ID in ops.dq_results, where it runs, and what
    a failure does."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    layer: Layer
    severity: Severity
    table_name: str
    description: str = Field(min_length=10)


class RuleResult(BaseModel):
    """One rule's outcome in one run: a row of ops.dq_results."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: RuleSpec
    failed_count: int = Field(ge=0)
    checked_count: int | None = Field(default=None, ge=0)


class TableChecksum(BaseModel):
    """A table's row count and an order-independent checksum of its rows."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rows: int = Field(ge=0)
    # The sum of a 64-bit hash of each row, as text: it outgrows a 64-bit integer.
    checksum: str


class ChecksumSnapshot(BaseModel):
    """Checksums of every table and view in some schemas, by schema.table."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tables: dict[str, TableChecksum]

    def differences(self, *, later: "ChecksumSnapshot") -> list[str]:
        """What differs in a later snapshot: one line per table that changed,
        appeared or disappeared. Empty when both are the same."""
        lines: list[str] = []
        for name in sorted(self.tables.keys() | later.tables.keys()):
            before, after = self.tables.get(name), later.tables.get(name)
            if before is None:
                lines.append(f"{name}: new table")
            elif after is None:
                lines.append(f"{name}: gone")
            elif before != after:
                lines.append(
                    f"{name}: {before.rows} rows -> {after.rows} rows, checksum "
                    f"{'changed' if before.checksum != after.checksum else 'same'}"
                )
        return lines
