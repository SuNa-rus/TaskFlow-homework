import logging
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.logging_config import configure_logging
from app.main import app, engine
from app.database import get_db


@pytest.mark.parametrize("level", ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
def test_env_filter(monkeypatch, caplog, level):
    monkeypatch.setenv("LOG_LEVEL", level)
    caplog.set_level(logging.DEBUG)
    logger = configure_logging()
    try:
        for severity in (10, 20, 30, 40, 50):
            logger.log(severity, "probe-%s", severity)
        assert [r.levelno for r in caplog.records if r.name == "taskflow"] == [
            n for n in (10, 20, 30, 40, 50) if n >= getattr(logging, level)
        ]
    finally:
        logger.setLevel(logging.NOTSET)


def test_request_logs(client, caplog):
    caplog.set_level(logging.DEBUG, logger="taskflow")
    client.get("/health")
    client.get("/v1/tasks/999999")
    levels = {r.levelno for r in caplog.records if r.name == "taskflow"}
    assert {logging.DEBUG, logging.INFO, logging.WARNING} <= levels


def test_error_log(client, caplog):
    class BrokenDB:
        def execute(self, *_):
            raise OperationalError("test", {}, Exception("offline"))

    app.dependency_overrides[get_db] = lambda: BrokenDB()
    try:
        with caplog.at_level(logging.ERROR, logger="taskflow"):
            assert client.get("/health").status_code == 503
        assert "Database health check failed" in caplog.text
    finally:
        app.dependency_overrides.clear()


def test_critical_log(monkeypatch, caplog):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    with patch.object(engine, "connect", side_effect=OperationalError("test", {}, Exception("offline"))):
        with pytest.raises(RuntimeError, match="Database unavailable"):
            with TestClient(app):
                pass
    assert any(r.levelno == logging.CRITICAL and "startup" in r.message for r in caplog.records)


def test_invalid_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INVALID")
    with pytest.raises(ValueError):
        configure_logging()


@pytest.mark.parametrize("value,expected", [(" debug ", logging.DEBUG), ("wArNiNg", logging.WARNING)])
def test_normalized_level(monkeypatch, value, expected):
    monkeypatch.setenv("LOG_LEVEL", value)
    logger = logging.getLogger("taskflow")
    previous = logger.level
    try:
        assert configure_logging().level == expected
    finally:
        logger.setLevel(previous)


def test_default_level(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    logger = logging.getLogger("taskflow")
    previous = logger.level
    try:
        assert configure_logging().level == logging.INFO
    finally:
        logger.setLevel(previous)


def test_invalid_level_not_echoed(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "unexpected-value")
    with pytest.raises(ValueError, match="Invalid LOG_LEVEL") as error:
        configure_logging()
    assert "unexpected-value" not in str(error.value).lower()
