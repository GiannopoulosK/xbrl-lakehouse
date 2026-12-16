import argparse
import logging
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from pyspark.sql import SparkSession

from xbrl_lakehouse.bronze.financial_statements import FinancialStatementsLoader
from xbrl_lakehouse.bronze.quality import BronzeQualityChecker
from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.bronze.tables import EDGAR_FSDS
from xbrl_lakehouse.common.logs import Logs

logger = logging.getLogger(__name__)


class BronzeCli:
    """The xbrl-bronze command: the Bronze task of the pipeline job."""

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="xbrl-bronze",
            description="Load new landed files into the Bronze and ops tables.",
            # A flag the job passes must be spelled in full: an abbreviation
            # would keep working after the flag it abbreviates was renamed.
            allow_abbrev=False,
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
        parser.add_argument(
            "--run-id", required=True, help="job run ID, recorded in ops.dq_results"
        )
        return parser

    @staticmethod
    def parse_config(*, argv: Sequence[str] | None = None) -> BronzeConfig:
        """The config from the arguments. A value the config refuses ends the
        program like a bad argument: a usage message and exit status 2."""
        parser = BronzeCli.build_parser()
        args = parser.parse_args(argv)
        try:
            return BronzeConfig(
                catalog=args.catalog,
                bronze_schema=args.bronze_schema,
                ops_schema=args.ops_schema,
                landing_root=args.landing_root,
                checkpoint_root=args.checkpoint_root,
                run_id=args.run_id,
            )
        except ValidationError as exc:
            problems = "; ".join(
                f"--{'-'.join(str(p) for p in e['loc']).replace('_', '-')}: {e['msg']}"
                for e in exc.errors()
            )
            parser.error(problems)

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        Logs.configure()
        config = BronzeCli.parse_config(argv=argv)
        spark = SparkSession.builder.getOrCreate()
        result = BronzeLoader(spark=spark, config=config).load()
        # After the streams: it reads the manifest they load.
        result.rows[EDGAR_FSDS.name] = FinancialStatementsLoader(
            spark=spark, config=config
        ).load()
        logger.info(
            "Bronze done: %s",
            ", ".join(f"{name} +{rows}" for name, rows in result.rows.items()),
        )
        checks = BronzeQualityChecker(spark=spark, config=config).run()
        failing = [r.rule.rule_id for r in checks if r.failed_count]
        logger.info(
            "Bronze checks: %d rules, %d with failures%s",
            len(checks),
            len(failing),
            f" ({', '.join(failing)})" if failing else "",
        )
        return 0


if __name__ == "__main__":
    sys.exit(BronzeCli.main())
