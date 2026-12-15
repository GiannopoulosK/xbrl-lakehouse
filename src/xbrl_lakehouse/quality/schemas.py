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
