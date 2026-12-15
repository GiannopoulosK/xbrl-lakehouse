import json  # noqa: F401  (available in the shell)
import tempfile
from pathlib import Path

from IPython import get_ipython
from pydantic import ValidationError

from xbrl_lakehouse.common.schemas import Universe
from xbrl_lakehouse.ingest.settings import IngestSettings
from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage
from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.settings import SecSettings

ipython = get_ipython()
if ipython is not None:
    # Reload changed modules before each command, so edits apply without a restart.
    ipython.run_line_magic("load_ext", "autoreload")
    ipython.run_line_magic("autoreload", "2")

universe = Universe.load()
tmp = LocalStorage(root=Path(tempfile.mkdtemp(prefix="xbrl-shell-")))

sec: SecClient | None
try:
    sec = SecClient(settings=SecSettings())
except ValidationError as exc:
    sec = None
    print(f"sec is None: {exc.errors()[0]['msg']} (set SEC_USER_AGENT in .env)")

db: DatabricksClient | None
volume: VolumeStorage | None
try:
    db = DatabricksClient.from_settings(settings=DatabricksSettings())
    volume = VolumeStorage(client=db, root=IngestSettings().landing_root)
except ValidationError:
    db = volume = None
    print("db and volume are None: set DATABRICKS_HOST and DATABRICKS_TOKEN in .env")

print(
    """
universe  config/universe.toml            universe.companies
sec       SecClient (real SEC calls)      sec.get_company_facts(cik=320193)
db        DatabricksClient                db.list_directory(path="/Volumes/...")
volume    landing volume storage          volume.list_files(prefix="manifests")  (writes are real)
tmp       LocalStorage in a temp folder   safe place to try writes
json      imported
"""
)
