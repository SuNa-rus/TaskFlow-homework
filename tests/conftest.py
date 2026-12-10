import os
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.engine import make_url

# CI provides a dedicated PostgreSQL database; local fallback is a new SQLite file.
_temp = tempfile.TemporaryDirectory()
_configured_url = os.environ.get("DATABASE_URL")
if _configured_url is None:
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(_temp.name) / 'test.db'}"
else:
    url = make_url(_configured_url)
    if url.get_backend_name() != "postgresql" or url.database != "taskflow_test":
        raise RuntimeError("Tests require a dedicated PostgreSQL taskflow_test database or unset DATABASE_URL")

from app.database import engine, Base  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrate():
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield
    command.downgrade(cfg, "base")
    engine.dispose()
    _temp.cleanup()


@pytest.fixture
def client():
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(delete(table))
    with TestClient(app) as test_client:
        yield test_client
