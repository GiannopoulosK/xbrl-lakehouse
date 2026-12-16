import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from xbrl_lakehouse.common.logs import Logs
from xbrl_lakehouse.common.schemas import DEFAULT_UNIVERSE_PATH, Universe
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestResult, IngestRun
from xbrl_lakehouse.ingest.service import EdgarIngestionService
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.settings import SecSettings

logger = logging.getLogger(__name__)


class IngestCli:
    """The xbrl-ingest command."""

    # Exit codes. 2 is also what argparse returns for bad arguments.
    OK = 0
    SOME_FILES_FAILED = 1
    BAD_ARGUMENTS = 2
    RUN_STOPPED = 3

    EXAMPLES = """examples:
  xbrl-ingest edgar                    every EDGAR company in config/universe.toml
  xbrl-ingest edgar --cik 320193       one company
  xbrl-ingest edgar --local-dir out/   a local folder instead of the volume

exit status:
  0  every file was downloaded (or found unchanged)
  1  some downloads failed; the rest of the run completed
  2  bad arguments, or a CIK not in the universe file
  3  the run stopped early: a 403 from the SEC, or a storage error
"""

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="xbrl-ingest",
            description="Download source files into the landing volume.",
            allow_abbrev=False,
        )
        sources = parser.add_subparsers(dest="source", required=True)

        edgar = sources.add_parser(
            EdgarIngestionService.SOURCE,
            help="SEC submissions, Company Facts and listed data sets quarters",
            epilog=IngestCli.EXAMPLES,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
        edgar.add_argument(
            "--config", type=Path, default=DEFAULT_UNIVERSE_PATH, help="universe file"
        )
        edgar.add_argument(
            "--cik", type=int, action="append", help="only this CIK (repeatable)"
        )
        target = edgar.add_mutually_exclusive_group()
        target.add_argument(
            "--local-dir", type=Path, help="write to this folder instead of the volume"
        )
        target.add_argument(
            "--landing-root",
            type=IngestSettings.parse_landing_root,
            help="volume root (default: XBRL_LANDING_ROOT or its default)",
        )
        edgar.add_argument("-v", "--verbose", action="store_true", help="debug logging")
        return parser

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        args = IngestCli.build_parser().parse_args(argv)
        Logs.configure(verbose=args.verbose)

        if not args.config.is_file():
            logger.error(
                "Universe file %s not found. Run from the repository root, "
                "or pass --config.",
                args.config.resolve(),
            )
            return IngestCli.BAD_ARGUMENTS
        companies = Universe.load(path=args.config).companies_for(
            source=EdgarIngestionService.SOURCE
        )
        if args.cik:
            unknown = set(args.cik) - {c.cik for c in companies}
            if unknown:
                logger.error("CIKs not in %s: %s", args.config, sorted(unknown))
                return IngestCli.BAD_ARGUMENTS
            companies = tuple(c for c in companies if c.cik in args.cik)

        storage: Storage
        if args.local_dir:
            storage = LocalStorage(root=args.local_dir)
        else:
            root = args.landing_root or IngestSettings().landing_root
            storage = VolumeStorage(
                client=DatabricksClient.from_settings(settings=DatabricksSettings()),
                root=root,
            )

        run = IngestRun.start()
        logger.info(
            "Run %s: %d companies to %s",
            run.run_id,
            len(companies),
            storage.location(path=""),
        )
        with SecClient(settings=SecSettings()) as sec:
            service = EdgarIngestionService(source=sec, storage=storage, run=run)
            try:
                result = service.ingest(companies=companies)
            except Exception:
                logger.exception("Run %s stopped early", run.run_id)
                IngestCli.log_summary(result=service.result, outcome="stopped")
                return IngestCli.RUN_STOPPED

        IngestCli.log_summary(result=result, outcome="done")
        return IngestCli.SOME_FILES_FAILED if result.failures else IngestCli.OK

    @staticmethod
    def log_summary(*, result: IngestResult, outcome: str) -> None:
        logger.info(
            "Run %s %s: %d uploaded, %d unchanged, %d failed. Manifest: %s",
            result.run.run_id,
            outcome,
            result.count(status=FileStatus.UPLOADED),
            result.count(status=FileStatus.UNCHANGED),
            len(result.failures),
            result.manifest_location or "not written",
        )


if __name__ == "__main__":
    sys.exit(IngestCli.main())
