import argparse
import logging
import re
import sys
from collections.abc import Sequence

from xbrl_lakehouse.common.logs import Logs
from xbrl_lakehouse.integrations.databricks.errors import DatabricksError
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
from xbrl_lakehouse.integrations.databricks.sql_client import DatabricksSqlClient
from xbrl_lakehouse.integrations.postgres.client import PostgresClient
from xbrl_lakehouse.integrations.postgres.errors import PostgresError
from xbrl_lakehouse.serving.errors import EmptyGoldTableError
from xbrl_lakehouse.serving.service import GoldSync
from xbrl_lakehouse.serving.settings import SyncSettings

logger = logging.getLogger("sync")


class SyncCli:
    """`make sync`: copy a target's Gold into the API's Postgres. Not a command of
    the wheel: Free Edition jobs may only reach trusted domains (ADR 2)."""

    @staticmethod
    def identifier(value: str, /) -> str:
        """Positional only: argparse calls it with the text."""
        if not re.fullmatch(r"\w+", value, re.ASCII):
            raise argparse.ArgumentTypeError(f"not a plain name: {value!r}")
        return value

    @staticmethod
    def build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            description="Copy Gold into the API's Postgres.", allow_abbrev=False
        )
        parser.add_argument("--catalog", required=True, type=SyncCli.identifier)
        parser.add_argument("--gold-schema", required=True, type=SyncCli.identifier)
        parser.add_argument("--warehouse-id", required=True, type=SyncCli.identifier)
        return parser

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        args = SyncCli.build_parser().parse_args(argv)
        Logs.configure(chatty=(*Logs.CHATTY, "databricks"))
        target = PostgresClient(url=SyncSettings().database_url.get_secret_value())
        try:
            logger.info("%s -> %s", args.gold_schema, target.location)
            rows = GoldSync(
                source=DatabricksSqlClient.from_settings(
                    settings=DatabricksSettings(), warehouse_id=args.warehouse_id
                ),
                source_schema=f"`{args.catalog}`.`{args.gold_schema}`",
                target=target,
            ).run()
        except (DatabricksError, PostgresError, EmptyGoldTableError) as exc:
            logger.error("Nothing was changed: %s", exc)
            return 1
        logger.info("Copied %d tables, %d rows", len(rows), sum(rows.values()))
        return 0


if __name__ == "__main__":
    sys.exit(SyncCli.main())
