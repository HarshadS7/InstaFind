"""Shared test fixtures."""

from __future__ import annotations

import pytest

from engine.store.db import Store


@pytest.fixture
def store():
    with Store() as s:
        yield s
