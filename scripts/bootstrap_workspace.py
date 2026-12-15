import argparse
import logging
import sys
from collections.abc import Sequence

from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.schemas import VolumePath
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings

logger = logging.getLogger("bootstrap")


class WorkspaceBootstrapper:
    """Creates the workspace objects the bundle does not own (ADR 4).

    The catalog and the landing volume hold data that every target shares and that
    must survive a `bundle destroy`, so they live outside the bundle. Running this
    again changes nothing, and it never deletes anything.
    """

    CATALOG_COMMENT = "Financial-reporting lakehouse built from XBRL filings"
    SCHEMA_COMMENT = "Volumes only: raw files from the downloader"
    VOLUME_COMMENT = "Raw downloads, written once and never overwritten (ADR 3)"

    def __init__(self, *, client: DatabricksClient, landing: VolumePath) -> None:
        self._client = client
        self._landing = landing

    def run(self) -> None:
        landing = self._landing
        self._report(
            name=f"catalog {landing.catalog}",
            created=self._client.ensure_catalog(
                name=landing.catalog, comment=self.CATALOG_COMMENT
            ),
        )
        self._report(
            name=f"schema {landing.catalog}.{landing.schema_name}",
            created=self._client.ensure_schema(
                catalog=landing.catalog,
                name=landing.schema_name,
                comment=self.SCHEMA_COMMENT,
            ),
        )
        self._report(
            name=f"volume {landing.path}",
            created=self._client.ensure_volume(
                catalog=landing.catalog,
                schema=landing.schema_name,
                name=landing.volume,
                comment=self.VOLUME_COMMENT,
            ),
        )

    @staticmethod
    def _report(*, name: str, created: bool) -> None:
        logger.info("%s: %s", name, "created" if created else "exists")

    @staticmethod
    def main(*, argv: Sequence[str] | None = None) -> int:
        parser = argparse.ArgumentParser(
            description="Create the catalog, landing schema and landing volume."
        )
        parser.add_argument(
            "--landing-root",
            type=IngestSettings.parse_landing_root,
            help="landing volume (default: XBRL_LANDING_ROOT or its default)",
        )
        args = parser.parse_args(argv)
        logging.basicConfig(level=logging.INFO, format="%(message)s")

        landing = VolumePath.parse(
            path=args.landing_root or IngestSettings().landing_root
        )
        client = DatabricksClient.from_settings(settings=DatabricksSettings())
        WorkspaceBootstrapper(client=client, landing=landing).run()
        return 0


if __name__ == "__main__":
    sys.exit(WorkspaceBootstrapper.main())
