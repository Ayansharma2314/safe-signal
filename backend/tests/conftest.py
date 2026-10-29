from __future__ import annotations

import os
import tempfile

_TEST_DIR = tempfile.mkdtemp(prefix="safesignal-tests-")
os.environ["SAFESIGN_DATABASE_URL"] = f"sqlite:///{_TEST_DIR}/test.db".replace("\\", "/")
os.environ["SAFESIGN_LLM_ENABLED"] = "false"
os.environ["SAFESIGN_LLM_API_KEY"] = ""
os.environ["SAFESIGN_SEED_ON_STARTUP"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import get_engine, get_session_factory, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=get_engine())
    init_db()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session():
    with get_session_factory()() as db_session:
        yield db_session
