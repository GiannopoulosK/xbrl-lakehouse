import argparse
import logging
import sys
from collections.abc import Sequence

from pyspark.sql import SparkSession

from xbrl_lakehouse.silver.metrics import MetricsBuilder
from xbrl_lakehouse.silver.schemas import MetricsConfig, SilverConfig, SilverStream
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
        parser.add_argument(
            "--stream",
            required=True,
            type=SilverStream,
            choices=list(SilverStream),
            help="Bronze table to read: edgar_<stream>, esef_xbrl_json or ecb_exr",
        )
        parser.add_argument("--catalog", required=True)
        parser.add_argument("--bronze-schema", required=True)
        parser.add_argument("--silver-schema", required=True)
        parser.add_argument(
            "--checkpoint-root", required=True, help="volume for stream checkpoints"
        )
        return parser

    @staticmethod
    def parse_args(
        *,
        argv: Sequence[str] | None = None,
    ) -> tuple[SilverStream, SilverConfig]:
        args = SilverCli.build_parser().parse_args(argv)
        return args.stream, SilverConfig(
            catalog=args.catalog,
            bronze_schema=args.bronze_schema,
            silver_schema=args.silver_schema,
            checkpoint_root=args.checkpoint_root,
        )

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        stream, config = SilverCli.parse_args(argv=argv)
        spark = SparkSession.builder.getOrCreate()
        result = SilverLoader(spark=spark, config=config).load(stream=stream)
        for name, rows in result.rows.items():
            logger.info(
                "%s v%d: %d inserted, %d updated, %d rows",
                name,
                config.pipeline_version,
                result.inserted[name],
                result.updated[name],
                rows,
            )
        if stream is SilverStream.SUBMISSIONS:
            logger.info("Amendment links changed: %d", result.amendments_linked)
        return 0


class MetricsCli:
    """The xbrl-metrics command: the silver_metrics task of the pipeline job."""

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="xbrl-metrics",
            description="Rebuild silver.metric_values from silver.facts and the"
            " metric mapping.",
        )
        parser.add_argument("--catalog", required=True)
        parser.add_argument("--silver-schema", required=True)
        parser.add_argument("--ops-schema", required=True)
        parser.add_argument(
            "--run-id", required=True, help="job run ID, recorded in ops.dq_results"
        )
        return parser

    @staticmethod
    def parse_args(*, argv: Sequence[str] | None = None) -> MetricsConfig:
        args = MetricsCli.build_parser().parse_args(argv)
        return MetricsConfig(
            catalog=args.catalog,
            silver_schema=args.silver_schema,
            ops_schema=args.ops_schema,
            run_id=args.run_id,
        )

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        config = MetricsCli.parse_args(argv=argv)
        spark = SparkSession.builder.getOrCreate()
        result = MetricsBuilder(spark=spark, config=config).build()
        logger.info(
            "metric_values v%d, mapping v%d (%d rows): %d values (%d derived),"
            " nulls %s, %d facts quarantined",
            config.pipeline_version,
            result.mapping_version,
            result.mapping_rows,
            result.values,
            result.derived,
            result.nulls,
            result.quarantined,
        )
        return 0


if __name__ == "__main__":
    sys.exit(SilverCli.main())
