import tomllib
from pathlib import Path

from xbrl_lakehouse.common.schemas import Universe

DEFAULT_UNIVERSE_PATH = Path("config/universe.toml")


def load_universe(path: Path = DEFAULT_UNIVERSE_PATH) -> Universe:
    with path.open("rb") as f:
        return Universe.model_validate(tomllib.load(f))
