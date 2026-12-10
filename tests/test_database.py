import shutil
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from app import models
from app.database import engine


def test_revision_template(tmp_path):
    source = Path(__file__).resolve().parents[1] / "alembic"
    target = tmp_path / "alembic"
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    config = Config()
    config.set_main_option("script_location", str(target))
    revision = command.revision(config, message="template check")
    assert revision.down_revision == "0001"
    assert callable(revision.module.upgrade)
    assert callable(revision.module.downgrade)


@pytest.mark.parametrize("model,values", [
    (models.User, {"email": "bad-role@example.com", "display_name": "User", "role": "invalid"}),
    (models.Label, {"name": "Bad color", "color": "bad"}),
])
def test_database_check_constraints(client, model, values):
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert(model).values(**values))


@pytest.mark.parametrize("field,value", [("status", "invalid"), ("priority", "invalid")])
def test_task_check_constraints(client, field, value):
    project = client.post("/v1/projects", json={"name": "Constraints"}).json()
    values = {"project_id": project["id"], "title": "Invalid task", field: value}
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert(models.Task).values(**values))
    with engine.connect() as connection:
        assert connection.scalars(select(models.Task.id)).all() == []


def test_postgres_hex_constraint(client):
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL-specific regular expression constraint")
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert(models.Label).values(name="Invalid hex", color="#xyzxyz"))


def test_database_comment_body_constraint(client):
    user = client.post("/v1/users", json={"email": "author@example.com", "display_name": "Author"}).json()
    project = client.post("/v1/projects", json={"name": "Constraints"}).json()
    task = client.post("/v1/tasks", json={"project_id": project["id"], "title": "Task"}).json()
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(insert(models.Comment).values(task_id=task["id"], author_id=user["id"], body="   "))
