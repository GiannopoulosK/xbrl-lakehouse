import argparse
import logging
import sys
from collections.abc import Sequence

from pyspark.sql import SparkSession

from xbrl_lakehouse.silver.schemas import SilverConfig
from xbrl_lakehouse.silver.service import SilverLoader

logger = logging.getLogger("xbrl_lakehouse.silver")


class SilverCli:
    """The xbrl-silver command: the Silver task of the pipeline job."""

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="xbrl-silver",
            description="Merge new Bronze rows into the Silver tables.",
        )
        parser.add_argument("--catalog", required=True)
        parser.add_argument("--bronze-schema", required=True)
        parser.add_argument("--silver-schema", required=True)
        parser.add_argument(
            "--checkpoint-root", required=True, help="volume for stream checkpoints"
        )
        return parser

    @staticmethod
    def parse_config(argv: Sequence[str] | None = None) -> SilverConfig:
        args = SilverCli.build_parser().parse_args(argv)
        return SilverConfig(
            catalog=args.catalog,
            bronze_schema=args.bronze_schema,
            silver_schema=args.silver_schema,
            checkpoint_root=args.checkpoint_root,
        )

    @staticmethod
    def main(argv: Sequence[str] | None = None) -> int:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        config = SilverCli.parse_config(argv)
        spark = SparkSession.builder.getOrCreate()
        result = SilverLoader(spark, config).load()
        for name, rows in result.rows.items():
            logger.info(
                "%s v%d: %d inserted, %d updated, %d rows",
                name,
                config.pipeline_version,
                result.inserted[name],
                result.updated[name],
                rows,
            )
        logger.info("Amendment links changed: %d", result.amendments_linked)
        return 0


if __name__ == "__main__":
    sys.exit(SilverCli.main())
