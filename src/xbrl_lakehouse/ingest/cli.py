import argparse
import logging
import signal
import sys
from collections.abc import Sequence
from pathlib import Path
from types import FrameType

from xbrl_lakehouse.common.logs import Logs
from xbrl_lakehouse.common.schemas import DEFAULT_UNIVERSE_PATH, Universe
from xbrl_lakehouse.ingest.ecb_service import EcbIngestionService
from xbrl_lakehouse.ingest.esef_service import EsefIngestionService
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestResult, IngestRun
from xbrl_lakehouse.ingest.service import EdgarIngestionService
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
from xbrl_lakehouse.integrations.ecb.client import EcbClient
from xbrl_lakehouse.integrations.ecb.settings import EcbSettings
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.settings import SecSettings
from xbrl_lakehouse.integrations.xbrl_filings.client import XbrlFilingsClient
from xbrl_lakehouse.integrations.xbrl_filings.settings import XbrlFilingsSettings

logger = logging.getLogger(__name__)


class IngestCli:
    """The xbrl-ingest command."""

    # Exit codes. 2 is also what argparse returns for bad arguments.
    OK = 0
    SOME_FILES_FAILED = 1
    BAD_ARGUMENTS = 2
    RUN_STOPPED = 3

    EXIT_STATUS = """exit status:
  0  every file was downloaded (or found unchanged)
  1  some downloads failed; the rest of the run completed
  2  bad arguments, or a company not in the universe file
  3  the run stopped early: a 403 from the SEC, or a storage error
"""
    EXAMPLES = """examples:
  xbrl-ingest edgar                    every EDGAR company in config/universe.toml
  xbrl-ingest edgar --cik 320193       one company
  xbrl-ingest edgar --limit 50         the next 50 companies
  xbrl-ingest edgar --local-dir out/   a local folder instead of the volume
  xbrl-ingest esef                     every ESEF company's annual reports
  xbrl-ingest esef --lei 2138001CNF45JP5XZK38
  xbrl-ingest ecb                      euro reference rates, by year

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
            epilog=IngestCli.EXAMPLES + IngestCli.EXIT_STATUS,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
        some = edgar.add_mutually_exclusive_group()
        some.add_argument(
            "--cik", type=int, action="append", help="only this CIK (repeatable)"
        )
        some.add_argument(
            "--limit",
            type=IngestCli.positive,
            help="at most this many companies: those not downloaded yet, then those"
            " downloaded longest ago",
        )
        esef = sources.add_parser(
            EsefIngestionService.SOURCE,
            help="ESEF annual reports from filings.xbrl.org (ADR 13)",
            epilog=IngestCli.EXAMPLES + IngestCli.EXIT_STATUS,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
        esef.add_argument("--lei", action="append", help="only this LEI (repeatable)")
        ecb = sources.add_parser(
            EcbIngestionService.SOURCE,
            help="ECB euro reference rates, one file per year (ADR 15)",
            epilog=IngestCli.EXAMPLES + IngestCli.EXIT_STATUS,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            allow_abbrev=False,
        )
        for source in (edgar, esef, ecb):
            source.add_argument(
                "--config",
                type=Path,
                default=DEFAULT_UNIVERSE_PATH,
                help="universe file",
            )
            target = source.add_mutually_exclusive_group()
            target.add_argument(
                "--local-dir",
                type=Path,
                help="write to this folder instead of the volume",
            )
            target.add_argument(
                "--landing-root",
                type=IngestSettings.parse_landing_root,
                help="volume root (default: XBRL_LANDING_ROOT or its default)",
            )
            source.add_argument(
                "-v", "--verbose", action="store_true", help="debug logging"
            )
        return parser

    @staticmethod
    def positive(value: str, /) -> int:
        """Positional only: argparse calls it as a `type`."""
        number = int(value)
        if number < 1:
            raise ValueError(f"not a positive number: {value}")
        return number

    @staticmethod
    def terminate(signum: int, frame: FrameType | None, /) -> None:
        """Turn SIGTERM (a timeout, a cancelled CI job) into SystemExit, so a
        stopped run still writes its manifest: without one, its uploaded files
        would be orphans, flagged in Bronze and uploaded again next time.

        Positional only: signal calls a handler with the number and frame."""
        raise SystemExit(128 + signum)

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        args = IngestCli.build_parser().parse_args(argv)
        Logs.configure(verbose=args.verbose)
        signal.signal(signal.SIGTERM, IngestCli.terminate)

        if not args.config.is_file():
            logger.error(
                "Universe file %s not found. Run from the repository root, "
                "or pass --config.",
                args.config.resolve(),
            )
            return IngestCli.BAD_ARGUMENTS
        universe = Universe.load(path=args.config)
        storage = IngestCli.storage(args=args)
        run = IngestRun.start()
        if args.source == EsefIngestionService.SOURCE:
            return IngestCli.ingest_esef(
                args=args, universe=universe, storage=storage, run=run
            )
        if args.source == EcbIngestionService.SOURCE:
            return IngestCli.ingest_ecb(storage=storage, run=run)
        companies = universe.edgar_companies
        if args.cik:
            unknown = set(args.cik) - {c.cik for c in companies}
            if unknown:
                logger.error("CIKs not in %s: %s", args.config, sorted(unknown))
                return IngestCli.BAD_ARGUMENTS
            companies = tuple(c for c in companies if c.cik in args.cik)

        logger.info(
            "Run %s: %d companies to %s",
            run.run_id,
            len(companies),
            storage.location(path=""),
        )
        with SecClient(settings=SecSettings()) as sec:
            service = EdgarIngestionService(source=sec, storage=storage, run=run)
            try:
                result = service.ingest(companies=companies, limit=args.limit)
            except Exception:
                logger.exception("Run %s stopped early", run.run_id)
                IngestCli.log_summary(result=service.result, outcome="stopped")
                return IngestCli.RUN_STOPPED

        IngestCli.log_summary(result=result, outcome="done")
        return IngestCli.SOME_FILES_FAILED if result.failures else IngestCli.OK

    @staticmethod
    def ingest_esef(
        *,
        args: argparse.Namespace,
        universe: Universe,
        storage: Storage,
        run: IngestRun,
    ) -> int:
        companies = universe.esef_companies
        if args.lei:
            unknown = set(args.lei) - {c.lei for c in companies}
            if unknown:
                logger.error("LEIs not in %s: %s", args.config, sorted(unknown))
                return IngestCli.BAD_ARGUMENTS
            companies = tuple(c for c in companies if c.lei in args.lei)
        logger.info(
            "Run %s: %d ESEF companies to %s",
            run.run_id,
            len(companies),
            storage.location(path=""),
        )
        settings = XbrlFilingsSettings()
        with XbrlFilingsClient(settings=settings) as client:
            service = EsefIngestionService(
                source=client,
                storage=storage,
                run=run,
                first_year=settings.first_index_year,
            )
            try:
                result = service.ingest(companies=companies)
            except Exception:
                logger.exception("Run %s stopped early", run.run_id)
                IngestCli.log_summary(result=service.result, outcome="stopped")
                return IngestCli.RUN_STOPPED
        IngestCli.log_summary(result=result, outcome="done")
        return IngestCli.SOME_FILES_FAILED if result.failures else IngestCli.OK

    @staticmethod
    def ingest_ecb(*, storage: Storage, run: IngestRun) -> int:
        logger.info(
            "Run %s: ECB reference rates to %s", run.run_id, storage.location(path="")
        )
        settings = EcbSettings()
        with EcbClient(settings=settings) as client:
            service = EcbIngestionService(
                source=client,
                storage=storage,
                run=run,
                first_year=settings.first_year,
            )
            try:
                result = service.ingest()
            except Exception:
                logger.exception("Run %s stopped early", run.run_id)
                IngestCli.log_summary(result=service.result, outcome="stopped")
                return IngestCli.RUN_STOPPED
        IngestCli.log_summary(result=result, outcome="done")
        return IngestCli.SOME_FILES_FAILED if result.failures else IngestCli.OK

    @staticmethod
    def storage(*, args: argparse.Namespace) -> Storage:
        """The local folder or the landing volume the arguments name."""
        storage: Storage
        if args.local_dir:
            storage = LocalStorage(root=args.local_dir)
        else:
            root = args.landing_root or IngestSettings().landing_root
            storage = VolumeStorage(
                client=DatabricksClient.from_settings(settings=DatabricksSettings()),
                root=root,
            )
        return storage

    @staticmethod
    def log_summary(*, result: IngestResult, outcome: str) -> None:
        logger.info(
            "Run %s %s: %d uploaded, %d unchanged, %d skipped, %d failed. Manifest: %s",
            result.run.run_id,
            outcome,
            result.count(status=FileStatus.UPLOADED),
            result.count(status=FileStatus.UNCHANGED),
            result.count(status=FileStatus.SKIPPED),
            len(result.failures),
            result.manifest_location or "not written",
        )


if __name__ == "__main__":
    sys.exit(IngestCli.main())
