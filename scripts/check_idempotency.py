import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
from xbrl_lakehouse.quality.checksums import TableChecksums
from xbrl_lakehouse.quality.schemas import ChecksumSnapshot

logger = logging.getLogger("idempotency")


class IdempotencyCli:
    """Validation criterion 3: a second run on the same input leaves Silver and
    Gold unchanged. `make idempotency` takes a snapshot, runs the job, takes
    another and compares them.

    snapshot  write the row count and checksum of every table and view in the
              schemas to a JSON file
    compare   exit 1 and list the tables that differ between two snapshots
    """

    SAME = 0
    DIFFERENT = 1

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="Snapshot and compare table checksums (criterion 3).",
            allow_abbrev=False,
        )
        commands = parser.add_subparsers(dest="command", required=True)
        snapshot = commands.add_parser("snapshot", allow_abbrev=False)
        snapshot.add_argument("--catalog", required=True)
        snapshot.add_argument(
            "--schema", required=True, action="append", help="repeatable"
        )
        snapshot.add_argument("--warehouse-id", required=True)
        snapshot.add_argument("--output", type=Path, required=True)
        compare = commands.add_parser("compare", allow_abbrev=False)
        compare.add_argument("before", type=Path)
        compare.add_argument("after", type=Path)
        return parser

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        args = IdempotencyCli.build_parser().parse_args(argv)
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        if args.command == "snapshot":
            client = DatabricksClient.from_settings(settings=DatabricksSettings())
            snapshot = TableChecksums(
                warehouse=client, warehouse_id=args.warehouse_id
            ).snapshot(catalog=args.catalog, schemas=args.schema)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(snapshot.model_dump_json(indent=1) + "\n")
            logger.info("%d tables -> %s", len(snapshot.tables), args.output)
            return IdempotencyCli.SAME
        return IdempotencyCli.compare(before=args.before, after=args.after)

    @staticmethod
    def compare(*, before: Path, after: Path) -> int:
        first = ChecksumSnapshot.model_validate_json(before.read_text())
        second = ChecksumSnapshot.model_validate_json(after.read_text())
        differences = first.differences(later=second)
        for line in differences:
            logger.error(line)
        logger.info(
            "%d tables, %d differ",
            len(first.tables.keys() | second.tables.keys()),
            len(differences),
        )
        return IdempotencyCli.DIFFERENT if differences else IdempotencyCli.SAME


if __name__ == "__main__":
    sys.exit(IdempotencyCli.main())
