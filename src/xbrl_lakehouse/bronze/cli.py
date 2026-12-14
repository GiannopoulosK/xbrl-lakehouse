import argparse
import logging
import sys
from collections.abc import Sequence

from pyspark.sql import SparkSession

from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.service import BronzeLoader

logger = logging.getLogger("xbrl_lakehouse.bronze")


class BronzeCli:
    """The xbrl-bronze command: the Bronze task of the pipeline job."""

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="xbrl-bronze",
            description="Load new landed files into the Bronze and ops tables.",
        )
        parser.add_argument("--catalog", required=True)
        parser.add_argument("--bronze-schema", required=True)
        parser.add_argument("--ops-schema", required=True)
        parser.add_argument(
            "--landing-root", required=True, help="landing volume, read only"
        )
        parser.add_argument(
            "--checkpoint-root", required=True, help="volume for stream checkpoints"
        )
        return parser

    @staticmethod
    def parse_config(argv: Sequence[str] | None = None) -> BronzeConfig:
        args = BronzeCli.build_parser().parse_args(argv)
        return BronzeConfig(
            catalog=args.catalog,
            bronze_schema=args.bronze_schema,
            ops_schema=args.ops_schema,
            landing_root=args.landing_root,
            checkpoint_root=args.checkpoint_root,
        )

    @staticmethod
    def main(argv: Sequence[str] | None = None) -> int:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        config = BronzeCli.parse_config(argv)
        spark = SparkSession.builder.getOrCreate()
        result = BronzeLoader(spark, config).load()
        logger.info(
            "Bronze done: %s",
            ", ".join(f"{name} +{rows}" for name, rows in result.rows.items()),
        )
        return 0


if __name__ == "__main__":
    sys.exit(BronzeCli.main())
