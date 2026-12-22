import pytest
from fastapi.testclient import TestClient

from cutter_slicer.app import create_app
from cutter_slicer.config import Settings


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        yield client
