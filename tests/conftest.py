import os
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.engine import make_url

# CI provides a dedicated PostgreSQL database; local fallback is temporary SQLite.
_temp = tempfile.TemporaryDirectory()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(_temp.name) / 'test.db'}")

if make_url(os.environ["DATABASE_URL"]).get_backend_name() != "sqlite" and make_url(os.environ["DATABASE_URL"]).database != "taskflow_test":
    raise RuntimeError("Tests require a dedicated taskflow_test database")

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
