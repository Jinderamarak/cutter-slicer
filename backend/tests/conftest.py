import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cutter_slicer.app import create_app
from cutter_slicer.config import Settings


@pytest.fixture
def slicer_behaviour(tmp_path_factory):
    """A file that tells the fake PrusaSlicer what to do."""
    path = tmp_path_factory.mktemp("slicer") / "behaviour"
    path.write_text("work")
    return path


@pytest.fixture
def settings(tmp_path, slicer_behaviour):
    fake = Path(__file__).with_name("fake_slicer.py")
    return Settings(data_dir=tmp_path, slicer=(sys.executable, str(fake), str(slicer_behaviour)))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client
