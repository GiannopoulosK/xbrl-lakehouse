import logging

import pytest

from xbrl_lakehouse.common.logs import Logs


@pytest.mark.parametrize(
    ("verbose", "level"), [(False, logging.WARNING), (True, logging.DEBUG)]
)
def test_chatty_libraries_are_quiet_unless_verbose(verbose: bool, level: int) -> None:
    Logs.configure(verbose=verbose, chatty=("xbrl_test_chatty",))

    assert logging.getLogger("xbrl_test_chatty").level == level
