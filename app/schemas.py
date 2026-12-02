from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, create_model, model_validator

Name255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Name200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Name64 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Id = Annotated[int, Field(gt=0)]
Role = Literal["operator", "admin"]
Status = Literal["open", "in_progress", "done"]
Priority = Literal["low", "medium", "high"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreate(Input):
    email: Email
    display_name: Name255
    role: Role = "operator"


class ProjectCreate(Input):
    name: Name200
    description: str | None = None


class LabelCreate(Input):
    name: Name64
    color: Color = "#6b7280"


class TaskCreate(Input):
    project_id: Id
    assignee_id: Id | None = None
    label_id: Id | None = None
    title: Name200
    description: str | None = None
    status: Status = "open"
    priority: Priority = "medium"


class CommentCreate(Input):
    task_id: Id
    author_id: Id
    body: Body


class Patch(Input):
    @model_validator(mode="after")
    def reject_nulls(self):
        for name in self.model_fields_set:
            if getattr(self, name) is None and name not in {"description", "assignee_id", "label_id"}:
                raise ValueError(f"{name} cannot be null")
        return self


def patch_model(create):
    fields = {name: (field.rebuild_annotation() | None, None) for name, field in create.model_fields.items()}
    return create_model(create.__name__.replace("Create", "Patch"), __base__=Patch, **fields)


class UserRead(UserCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class ProjectRead(ProjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class LabelRead(LabelCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class TaskRead(TaskCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    updated_at: datetime


class CommentRead(CommentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class HealthRead(BaseModel):
    status: str
