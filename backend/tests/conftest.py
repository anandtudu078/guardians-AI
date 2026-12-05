"""Shared test setup.

``config_store`` caches the policy row in-process for a few seconds to keep the
interception hot path off the database. That cache is module-global, so a value
saved by one test would otherwise be served to the next one.
"""

import pytest


@pytest.fixture(autouse=True)
def _reset_policy_cache():
    from app.services import config_store

    config_store.invalidate_policy_cache()
    yield
    config_store.invalidate_policy_cache()
