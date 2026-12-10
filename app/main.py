import logging
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query, Request, Response
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import engine, get_db
from app.logging_config import configure_logging

logger = logging.getLogger("taskflow")


@asynccontextmanager
async def lifespan(_app):
    configure_logging()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.critical("Database unavailable during startup")
        raise RuntimeError("Database unavailable") from None
    logger.info("TaskFlow started")
    yield
    logger.info("TaskFlow stopped")


app = FastAPI(title="TaskFlow API", version="1.1.0", lifespan=lifespan)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    started = perf_counter()
    route = request.url.path
    logger.debug("Request received: %s %s", request.method, route)
    try:
        response = await call_next(request)
    except Exception:
        logger.error("Unhandled request failure: %s %s", request.method, route)
        raise
    level = logging.WARNING if response.status_code >= 400 else logging.INFO
    if response.status_code >= 500:
        level = logging.ERROR
    logger.log(level, "%s %s status=%s duration_ms=%.2f", request.method, route,
               response.status_code, (perf_counter() - started) * 1000)
    return response


@app.get("/health", response_model=schemas.HealthRead)
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.error("Database health check failed")
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok"}


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("Database constraint conflict")
        raise HTTPException(409, "Unique value or foreign key conflict") from None
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database transaction failed")
        raise HTTPException(500, "Database operation failed") from None


def register(resource, model, create, read):
    router = APIRouter(prefix=f"/v1/{resource}", tags=[resource])
    patch = schemas.patch_model(create)

    def get_or_404(db, record_id):
        row = db.get(model, record_id)
        if row is None:
            logger.warning("Record not found: resource=%s id=%s", resource, record_id)
            raise HTTPException(404, "Record not found")
        return row

    def list_rows(db: Session = Depends(get_db)):
        return db.scalars(select(model).order_by(model.id)).all()

    def list_tasks(project_id: Annotated[int | None, Query(gt=0)] = None, status: schemas.Status | None = None,
                   db: Session = Depends(get_db)):
        query = select(model).order_by(model.id)
        if project_id is not None:
            query = query.where(model.project_id == project_id)
        if status is not None:
            query = query.where(model.status == status)
        return db.scalars(query).all()

    def list_comments(task_id: Annotated[int | None, Query(gt=0)] = None, db: Session = Depends(get_db)):
        query = select(model).order_by(model.id)
        if task_id is not None:
            query = query.where(model.task_id == task_id)
        return db.scalars(query).all()

    router.add_api_route("", {"tasks": list_tasks, "comments": list_comments}.get(resource, list_rows),
                         methods=["GET"], response_model=list[read])

    @router.get("/{record_id}", response_model=read)
    def get_row(record_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
        return get_or_404(db, record_id)

    @router.post("", response_model=read, status_code=201)
    def create_row(payload: create, db: Session = Depends(get_db)):
        row = model(**payload.model_dump())
        db.add(row)
        commit(db)
        db.refresh(row)
        logger.info("Created resource=%s id=%s", resource, row.id)
        return row

    @router.patch("/{record_id}", response_model=read)
    def update_row(record_id: Annotated[int, Path(gt=0)], payload: patch, db: Session = Depends(get_db)):
        row = get_or_404(db, record_id)
        for name, value in payload.model_dump(exclude_unset=True).items():
            setattr(row, name, value)
        commit(db)
        db.refresh(row)
        logger.info("Updated resource=%s id=%s", resource, row.id)
        return row

    @router.delete("/{record_id}", status_code=204, response_class=Response)
    def delete_row(record_id: Annotated[int, Path(gt=0)], db: Session = Depends(get_db)):
        db.delete(get_or_404(db, record_id))
        commit(db)
        logger.info("Deleted resource=%s id=%s", resource, record_id)
        return Response(status_code=204)

    app.include_router(router)


for resource, model, create, read in (
    ("users", models.User, schemas.UserCreate, schemas.UserRead),
    ("projects", models.Project, schemas.ProjectCreate, schemas.ProjectRead),
    ("labels", models.Label, schemas.LabelCreate, schemas.LabelRead),
    ("tasks", models.Task, schemas.TaskCreate, schemas.TaskRead),
    ("comments", models.Comment, schemas.CommentCreate, schemas.CommentRead),
):
    register(resource, model, create, read)
