from collections.abc import Mapping
from datetime import date

import pytest

from xbrl_lakehouse.api.cache import CachedReader


class CountingReader:
    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("down")
        return [{"call": self.calls}]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_a_repeated_query_is_answered_from_the_cache_until_it_expires() -> None:
    reader, clock = CountingReader(), Clock()
    cached = CachedReader(reader=reader, seconds=10, clock=clock)

    first = cached.query(statement="q", parameters={"a": 1})
    clock.now = 9
    assert cached.query(statement="q", parameters={"a": 1}) == first
    clock.now = 10
    assert cached.query(statement="q", parameters={"a": 1}) == [{"call": 2}]


def test_other_parameters_are_another_query() -> None:
    reader = CountingReader()
    cached = CachedReader(reader=reader, seconds=10)

    cached.query(statement="q", parameters={"a": 1})
    cached.query(statement="q", parameters={"a": 2})

    assert reader.calls == 2


def test_an_error_is_not_kept() -> None:
    reader = CountingReader()
    cached = CachedReader(reader=reader, seconds=10)
    reader.fail = True
    with pytest.raises(RuntimeError):
        cached.query(statement="q", parameters={})
    reader.fail = False

    assert cached.query(statement="q", parameters={}) == [{"call": 2}]


def test_the_oldest_query_is_dropped_when_full() -> None:
    reader = CountingReader()
    cached = CachedReader(reader=reader, seconds=10)
    for i in range(CachedReader.MAX_QUERIES + 1):
        cached.query(statement="q", parameters={"i": i})
    calls = reader.calls

    cached.query(statement="q", parameters={"i": CachedReader.MAX_QUERIES})
    assert reader.calls == calls
    cached.query(statement="q", parameters={"i": 0})
    assert reader.calls == calls + 1
