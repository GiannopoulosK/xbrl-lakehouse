import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from datetime import date
from threading import Lock

from xbrl_lakehouse.api.protocols import GoldReader


class CachedReader:
    """Keeps the rows of each query for a while. A repeated one costs nothing and
    does not wake a stopped warehouse. Errors are not kept. Two requests that miss
    at the same time both query."""

    MAX_QUERIES = 256

    def __init__(
        self,
        *,
        reader: GoldReader,
        seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._reader = reader
        self._seconds = seconds
        self._clock = clock
        self._lock = Lock()
        self._entries: OrderedDict[
            tuple[str, tuple[tuple[str, str | int | date], ...]],
            tuple[float, list[dict[str, object]]],
        ] = OrderedDict()

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        key = (statement, tuple(sorted(parameters.items())))
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0] > self._clock():
                return entry[1]
        rows = self._reader.query(statement=statement, parameters=parameters)
        with self._lock:
            self._entries[key] = (self._clock() + self._seconds, rows)
            self._entries.move_to_end(key)
            while len(self._entries) > self.MAX_QUERIES:
                self._entries.popitem(last=False)
        return rows
