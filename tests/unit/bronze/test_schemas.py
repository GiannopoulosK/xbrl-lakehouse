import pytest
from pydantic import ValidationError

from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.spark_schemas import MANIFEST_SCHEMA
from xbrl_lakehouse.ingest.schemas import ManifestRecord


def config() -> BronzeConfig:
    return BronzeConfig(
        catalog="xbrl_lakehouse",
        bronze_schema="dev_me_bronze",
        ops_schema="dev_me_ops",
        landing_root="/Volumes/xbrl_lakehouse/landing/raw_files/",
        checkpoint_root="/Volumes/xbrl_lakehouse/dev_me_ops/checkpoints",
        run_id="123",
    )


def test_manifest_schema_has_every_manifest_record_field_in_order() -> None:
    assert MANIFEST_SCHEMA.fieldNames() == list(ManifestRecord.model_fields)


def test_streams_write_to_the_target_schemas() -> None:
    c = config()

    assert c.companyfacts.table == "xbrl_lakehouse.dev_me_bronze.edgar_companyfacts"
    assert c.submissions.table == "xbrl_lakehouse.dev_me_bronze.edgar_submissions"
    assert c.manifest.table == "xbrl_lakehouse.dev_me_ops.ingest_manifest"


def test_streams_read_the_landing_layout() -> None:
    c = config()

    assert c.source(glob=c.companyfacts.glob) == (
        "/Volumes/xbrl_lakehouse/landing/raw_files/edgar/*/*/companyfacts_*.json"
    )
    assert c.source(glob=c.manifest.glob) == (
        "/Volumes/xbrl_lakehouse/landing/raw_files/manifests/*/*.jsonl"
    )


def test_each_stream_has_its_own_checkpoint() -> None:
    c = config()
    checkpoints = {
        c.checkpoint(stream=s) for s in (c.companyfacts, c.submissions, c.manifest)
    }

    assert len(checkpoints) == 3
    assert c.checkpoint(stream=c.manifest) == (
        "/Volumes/xbrl_lakehouse/dev_me_ops/checkpoints/bronze/ingest_manifest"
    )


def test_roots_must_be_volumes() -> None:
    with pytest.raises(ValidationError):
        BronzeConfig(
            catalog="c",
            bronze_schema="b",
            ops_schema="o",
            landing_root="/tmp/landing",
            checkpoint_root="/Volumes/c/o/checkpoints",
            run_id="123",
        )


@pytest.mark.parametrize(
    "landing_root",
    ["/Volumes/c/landing", "/Volumes/c/landing/raw_files/edgar", "/tmp/landing"],
)
def test_the_landing_root_is_a_volume_root(landing_root: str) -> None:
    with pytest.raises(ValidationError, match="not a volume root"):
        BronzeConfig(
            catalog="c",
            bronze_schema="b",
            ops_schema="o",
            landing_root=landing_root,
            checkpoint_root="/Volumes/c/o/checkpoints",
            run_id="123",
        )
