import pytest
from sqlalchemy import inspect

from app.database import engine


def create(client, resource, payload):
    response = client.post(f"/v1/{resource}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def seed(client):
    user = create(client, "users", {"email": "user@example.com", "display_name": "User"})
    project = create(client, "projects", {"name": "Project"})
    label = create(client, "labels", {"name": "Bug"})
    task = create(client, "tasks", {"title": "Task", "project_id": project["id"],
                                    "assignee_id": user["id"], "label_id": label["id"]})
    comment = create(client, "comments", {"task_id": task["id"], "author_id": user["id"], "body": "Note"})
    return {"users": user, "projects": project, "labels": label, "tasks": task, "comments": comment}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_tables(client):
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == {
        "users", "projects", "labels", "tasks", "comments"
    }


@pytest.mark.parametrize("resource,patch", [
    ("users", {"role": "admin"}), ("projects", {"name": "Updated"}),
    ("labels", {"color": "#FF0000"}), ("tasks", {"status": "done"}),
    ("comments", {"body": "Updated"}),
])
def test_crud(client, resource, patch):
    rows = seed(client)
    record = rows[resource]
    path = f"/v1/{resource}/{record['id']}"
    assert client.get(f"/v1/{resource}").json() == [record]
    assert client.get(path).json() == record
    result = client.patch(path, json=patch)
    assert result.status_code == 200, result.text
    for key, value in patch.items():
        assert result.json()[key] == value
    if resource == "users":
        assert client.delete(f"/v1/comments/{rows['comments']['id']}").status_code == 204
    response = client.delete(path)
    assert response.status_code == 204 and response.content == b""
    assert client.get(path).status_code == 404
    assert client.patch(path, json=patch).status_code == 404
    assert client.delete(path).status_code == 404


def test_filters(client):
    rows = seed(client)
    project, task = rows["projects"], rows["tasks"]
    assert client.get(f"/v1/tasks?project_id={project['id']}&status=open").json() == [task]
    assert client.get(f"/v1/tasks?project_id={project['id']}&status=done").json() == []
    assert client.get(f"/v1/comments?task_id={task['id']}").json() == [rows["comments"]]
    assert client.get("/v1/comments?task_id=999999").json() == []


def test_cascade(client):
    rows = seed(client)
    assert client.delete(f"/v1/projects/{rows['projects']['id']}").status_code == 204
    assert client.get("/v1/tasks").json() == []
    assert client.get("/v1/comments").json() == []
    assert len(client.get("/v1/users").json()) == 1


def test_set_null_and_restrict(client):
    rows = seed(client)
    user_id = rows["users"]["id"]
    task_id = rows["tasks"]["id"]
    assert client.delete(f"/v1/users/{user_id}").status_code == 409
    assert client.delete(f"/v1/comments/{rows['comments']['id']}").status_code == 204
    assert client.delete(f"/v1/users/{user_id}").status_code == 204
    assert client.delete(f"/v1/labels/{rows['labels']['id']}").status_code == 204
    task = client.get(f"/v1/tasks/{task_id}").json()
    assert task["assignee_id"] is None and task["label_id"] is None


def test_conflicts(client):
    rows = seed(client)
    assert client.post("/v1/users", json={"email": rows["users"]["email"], "display_name": "Other"}).status_code == 409
    assert client.post("/v1/labels", json={"name": rows["labels"]["name"]}).status_code == 409
    assert client.post("/v1/tasks", json={"title": "Bad", "project_id": 999999}).status_code == 409


@pytest.mark.parametrize("resource,payload", [
    ("users", {"email": "bad", "display_name": "A"}),
    ("users", {"email": "a@b.com", "display_name": "A", "role": "root"}),
    ("labels", {"name": "A", "color": "#123xyz"}),
    ("projects", {"name": "A", "id": 1}),
    ("tasks", {"title": "A", "project_id": 1, "status": "bad"}),
    ("comments", {"task_id": 1, "author_id": 1, "body": "   "}),
])
def test_validation(client, resource, payload):
    assert client.post(f"/v1/{resource}", json=payload).status_code == 422


def test_patch_validation(client):
    rows = seed(client)
    url = f"/v1/tasks/{rows['tasks']['id']}"
    for payload in ({"title": None}, {"status": "bad"}, {"id": 123}, {"title": ""}):
        assert client.patch(url, json=payload).status_code == 422
    assert client.patch(url, json={"label_id": None}).status_code == 200


@pytest.mark.parametrize("record_id", [0, -1])
def test_invalid_path_id(client, record_id):
    path = f"/v1/projects/{record_id}"
    assert client.get(path).status_code == 422
    assert client.patch(path, json={"name": "Updated"}).status_code == 422
    assert client.delete(path).status_code == 422


@pytest.mark.parametrize("path", [
    "/v1/tasks?project_id=0",
    "/v1/tasks?project_id=-1",
    "/v1/comments?task_id=0",
    "/v1/comments?task_id=-1",
])
def test_invalid_filter_id(client, path):
    assert client.get(path).status_code == 422
