"""Shared pytest setup. pytest loads this file by itself before any test in this folder.

incidents.py and recover.py remember things in module-level dictionaries (open incidents,
last restart times). Without a reset, one test's leftovers would leak into the next test.
"""

import pytest

from sentinel import incidents, recover


@pytest.fixture(autouse=True)
def clean_memory():
    """Each test starts with no open incidents and no past restarts, and leaves none behind."""
    incidents.open_incidents.clear()
    recover.last_restart.clear()
    yield
    incidents.open_incidents.clear()
    recover.last_restart.clear()
