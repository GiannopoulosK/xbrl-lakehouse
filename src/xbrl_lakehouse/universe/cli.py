import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from xbrl_lakehouse.common.logs import Logs
from xbrl_lakehouse.common.schemas import DEFAULT_UNIVERSE_PATH, Universe
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.settings import SecSettings
from xbrl_lakehouse.integrations.sp500.client import Sp500Client
from xbrl_lakehouse.integrations.sp500.settings import Sp500Settings
from xbrl_lakehouse.universe.service import UniverseBuilder, UniverseFile

logger = logging.getLogger("universe")


class UniverseCli:
    """`make universe`: add the S&P 500 companies config/universe.toml lacks."""

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        parser = argparse.ArgumentParser(
            description="Add the missing S&P 500 companies to the universe.",
            allow_abbrev=False,
        )
        parser.add_argument("--config", type=Path, default=DEFAULT_UNIVERSE_PATH)
        path: Path = parser.parse_args(argv).config
        Logs.configure()
        today = datetime.now(UTC).date()
        with SecClient(settings=SecSettings()) as sec:
            selection = UniverseBuilder(
                members=Sp500Client(settings=Sp500Settings()),
                concepts=sec,
                today=today,
            ).select(universe=Universe.load(path=path))
        path.write_text(
            UniverseFile.extended(
                text=path.read_text(encoding="utf-8"),
                companies=selection.added,
                today=today,
            ),
            encoding="utf-8",
        )
        for company in selection.left_out:
            logger.warning(
                "Left out %s (%s, CIK %d): %s",
                company.name,
                company.ticker,
                company.cik,
                company.reason,
            )
        logger.info(
            "Added %d companies, left out %d",
            len(selection.added),
            len(selection.left_out),
        )
        return 0


if __name__ == "__main__":
    sys.exit(UniverseCli.main())
