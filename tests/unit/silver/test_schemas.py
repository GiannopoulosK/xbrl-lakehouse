import pytest
from pydantic import ValidationError

from xbrl_lakehouse.silver.schemas import SilverConfig, SilverStream
from xbrl_lakehouse.silver.tables import ENTITIES, FACTS, FILINGS


def config() -> SilverConfig:
    return SilverConfig(
        catalog="xbrl_lakehouse",
        bronze_schema="dev_me_bronze",
        silver_schema="dev_me_silver",
        checkpoint_root="/Volumes/xbrl_lakehouse/dev_me_ops/checkpoints/",
    )


def test_locations_follow_the_target_schemas() -> None:
    c = config()

    assert c.bronze_table(stream=SilverStream.SUBMISSIONS) == (
        "xbrl_lakehouse.dev_me_bronze.edgar_submissions"
    )
    assert c.bronze_table(stream=SilverStream.COMPANYFACTS) == (
        "xbrl_lakehouse.dev_me_bronze.edgar_companyfacts"
    )
    assert c.table(table=FILINGS) == "xbrl_lakehouse.dev_me_silver.filings"
    assert c.table(table=ENTITIES) == "xbrl_lakehouse.dev_me_silver.entities"
    assert c.table(table=FACTS) == "xbrl_lakehouse.dev_me_silver.facts"


def test_each_pipeline_version_has_its_own_checkpoints() -> None:
    v1 = config()
    v2 = v1.model_copy(update={"pipeline_version": 2})

    assert v1.pipeline_version == SilverConfig.PIPELINE_VERSION == 1
    assert v1.checkpoint(stream=SilverStream.SUBMISSIONS) == (
        "/Volumes/xbrl_lakehouse/dev_me_ops/checkpoints/silver/v1/submissions"
    )
    assert v2.checkpoint(stream=SilverStream.SUBMISSIONS) != v1.checkpoint(
        stream=SilverStream.SUBMISSIONS
    )


def test_checkpoints_must_be_in_a_volume() -> None:
    with pytest.raises(ValidationError):
        SilverConfig(
            catalog="c",
            bronze_schema="b",
            silver_schema="s",
            checkpoint_root="/tmp/checkpoints",
        )
