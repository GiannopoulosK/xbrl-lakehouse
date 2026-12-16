from pyspark.sql import Column, functions as sf

from xbrl_lakehouse.quality.rules import Check, Rule
from xbrl_lakehouse.quality.schemas import Layer, RuleSpec, Severity


class LandedFileRules:
    """Checks on a landed file: a Bronze file row joined to the manifest's upload
    record for the same path (manifest_sha256, null when there is none)."""

    @staticmethod
    def without_manifest_record() -> tuple[Column, Column]:
        return (
            sf.col("manifest_sha256").isNull(),
            sf.lit("no uploaded manifest record has this path"),
        )

    @staticmethod
    def hash_mismatch() -> tuple[Column, Column]:
        return (
            sf.col("sha256") != sf.col("manifest_sha256"),
            sf.concat(
                sf.lit("SHA-256 "),
                sf.col("sha256"),
                sf.lit(" but the manifest has "),
                sf.col("manifest_sha256"),
            ),
        )

    @staticmethod
    def content_not_utf8() -> tuple[Column, Column]:
        return sf.col("content").isNull(), sf.lit("the file is not valid UTF-8")

    @staticmethod
    def path_outside_layout() -> tuple[Column, Column]:
        parts = ("dataset", "entity_id", "ingest_date", "ingest_run_id")
        return (
            sf.greatest(*(sf.col(p).isNull() for p in parts)),
            sf.lit("the path does not follow the landing layout (ADR 3)"),
        )


class ManifestRules:
    """Checks on ops.ingest_manifest rows, with `loaded`: whether a Bronze row has
    the record's path."""

    @staticmethod
    def unexpected_fields() -> tuple[Column, Column]:
        return (
            sf.col("_rescued_data").isNotNull(),
            sf.concat(sf.lit("fields not in the schema: "), sf.col("_rescued_data")),
        )

    @staticmethod
    def uploaded_file_not_loaded() -> tuple[Column, Column]:
        return (
            (sf.col("status") == "uploaded") & ~sf.col("loaded"),
            sf.lit("the manifest says uploaded, but no Bronze row has the path"),
        )


class DownloadRules:
    """Checks on the latest manifest record of each file a downloader run tried
    (entity, dataset and source URL)."""

    @staticmethod
    def latest_download_failed() -> tuple[Column, Column]:
        return (
            sf.col("status") == "failed",
            sf.concat(sf.lit("last attempt failed: "), sf.col("error")),
        )


class BronzeRule:
    """Bronze never blocks a file (ADR 5): every Bronze rule is a warning,
    recorded in ops.dq_results and logged."""

    @staticmethod
    def warning(
        *, rule_id: str, table_name: str, description: str, check: Check
    ) -> Rule:
        spec = RuleSpec(
            rule_id=rule_id,
            layer=Layer.BRONZE,
            severity=Severity.WARNING,
            table_name=table_name,
            description=description,
        )
        return Rule(spec=spec, check=check)


LANDED_FILE_RULES = (
    BronzeRule.warning(
        rule_id="file_without_manifest_record",
        table_name="bronze.edgar_*, bronze.esef_*, bronze.ecb_*",
        description="Every landed file has an uploaded record in a run manifest",
        check=LandedFileRules.without_manifest_record,
    ),
    BronzeRule.warning(
        rule_id="file_hash_mismatch",
        table_name="bronze.edgar_*, bronze.esef_*, bronze.ecb_*",
        description="A landed file's SHA-256 is the one its manifest record states",
        check=LandedFileRules.hash_mismatch,
    ),
    BronzeRule.warning(
        rule_id="content_not_utf8",
        table_name="bronze.edgar_*, bronze.esef_*, bronze.ecb_*",
        description="A landed file is valid UTF-8, so Bronze keeps its text",
        check=LandedFileRules.content_not_utf8,
    ),
    BronzeRule.warning(
        rule_id="path_outside_layout",
        table_name="bronze.edgar_*, bronze.esef_*, bronze.ecb_*",
        description="A landed file's path gives its dataset, entity, date and run (ADR 3)",
        check=LandedFileRules.path_outside_layout,
    ),
)
MANIFEST_RULES = (
    BronzeRule.warning(
        rule_id="manifest_unexpected_fields",
        table_name="ops.ingest_manifest",
        description="Manifest records have only the fields of the manifest schema",
        check=ManifestRules.unexpected_fields,
    ),
    BronzeRule.warning(
        rule_id="uploaded_file_not_loaded",
        table_name="ops.ingest_manifest",
        description="Every file a manifest records as uploaded is in Bronze",
        check=ManifestRules.uploaded_file_not_loaded,
    ),
)
DOWNLOAD_RULES = (
    BronzeRule.warning(
        rule_id="latest_download_failed",
        table_name="ops.ingest_manifest",
        description="The latest attempt to download each file succeeded",
        check=DownloadRules.latest_download_failed,
    ),
)
