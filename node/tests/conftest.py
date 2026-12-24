import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medchain.scenario import World  # noqa: E402


@pytest.fixture
def world():
    return World(n_validators=7, seed=1)
