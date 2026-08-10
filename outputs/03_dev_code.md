```python
# app.py
"""
Todo FastAPI application implementing CRUD operations with SQLite via SQLAlchemy.

This single-file module is structured modularly:
- Database setup and session management
- SQLAlchemy models
- Pydantic schemas
- CRUD utility functions
- FastAPI routes for health and todos
- Application startup/shutdown events and logging

Environment:
- DATABASE_URL: SQLAlchemy connection string (default: sqlite:///./todos.db)

Run:
- uvicorn app:app --reload
"""
from __future__ import annotations

import os
import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Generator, List, Optional, Dict, Any

from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    select,
)
from sqlalchemy.exc import SQLAlchemyError, NoResultFound
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.orm.exc import MultipleResultsFound

# Logging configuration
logger = logging.getLogger("todo_app")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
formatter = logging.Formatter(
    '{"time":"%(asctime)s","level":"%(levelname)s","name":"%(name)s","message":"%(message)s"}'
)
handler.setFormatter(formatter)
logger.addHandler(handler)

# Configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./todos.db")

# SQLAlchemy setup
Base = declarative_base()


def get_engine(database_url: str = DATABASE_URL):
    """
    Create SQLAlchemy engine. Encapsulated to allow testing with different DB URLs.
    """
    # For SQLite, check if file-based URL; create directories if needed
    if database_url.startswith("sqlite:///"):
        # Ensure directory exists for file DB
        path = database_url.replace("sqlite:///", "")
        dirpath = os.path.dirname(path)
        if dirpath and not os.path.exists(dirpath):
            try:
                os.makedirs(dirpath, exist_ok=True)
            except OSError:
                # Will let engine creation fail later if necessary
                logger.warning("Could not create directory for SQLite DB: %s", dirpath)
    # Echo disabled by default for performance; can be enabled via env var if needed
    return create_engine(database_url, connect_args={"check_same_thread": False} if database_url.startswith("sqlite") else {})


engine = get_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a SQLAlchemy session and ensures cleanup.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Models


class TodoModel(Base):
    """
    SQLAlchemy ORM model for Todo items.
    """

    __tablename__ = "todos"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    description = Column(String(1000), nullable=True)
    completed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


# Schemas


class CreateTodo(BaseModel):
    """
    Schema for creating a todo item.
    """

    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    completed: Optional[bool] = False

    @validator("title")
    def title_stripped(cls, v: str) -> str:
        return v.strip()


class UpdateTodo(BaseModel):
    """
    Schema for updating a todo item (full replacement of updatable fields).
    """

    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    completed: bool = Field(...)

    @validator("title")
    def title_stripped(cls, v: str) -> str:
        return v.strip()


class Todo(BaseModel):
    """
    Schema for Todo responses.
    """

    id: int
    title: str
    description: Optional[str]
    completed: bool
    created_at: str

    class Config:
        orm_mode = True


# CRUD operations


def _format_created_at(dt: datetime) -> str:
    """
    Format datetime as ISO 8601 UTC string ending with 'Z'.
    """
    # Ensure naive datetime representing UTC -> format without microseconds
    if dt.tzinfo is not None:
        # Convert to UTC naive
        dt = dt.astimezone().replace(tzinfo=None)
    return dt.replace(microsecond=0).isoformat() + "Z"


def create_todo(db: Session, payload: CreateTodo) -> TodoModel:
    """
    Create a new TodoModel in the database and return the persisted model.
    """
    try:
        todo = TodoModel(
            title=payload.title,
            description=payload.description,
            completed=payload.completed if payload.completed is not None else False,
            created_at=datetime.utcnow(),
        )
        db.add(todo)
        db.commit()
        db.refresh(todo)
        logger.info("Created todo id=%s title=%s", todo.id, todo.title)
        return todo
    except SQLAlchemyError as e:
        db.rollback()
        logger.error("Error creating todo: %s", e)
        raise


def list_todos(db: Session) -> List[TodoModel]:
    """
    Return all todos from the database.
    """
    try:
        todos = db.execute(select(TodoModel)).scalars().all()
        return todos
    except SQLAlchemyError as e:
        logger.error("Error listing todos: %s", e)
        raise


def get_todo(db: Session, todo_id: int) -> Optional[TodoModel]:
    """
    Retrieve a todo by id. Return None if not found.
    """
    try:
        todo = db.get(TodoModel, todo_id)
        return todo
    except SQLAlchemyError as e:
        logger.error("Error fetching todo id=%s: %s", todo_id, e)
        raise


def update_todo(db: Session, todo_id: int, payload: UpdateTodo) -> TodoModel:
    """
    Update an existing todo with full replacement semantics for updatable fields.
    Raises KeyError if not found.
    """
    try:
        todo = db.get(TodoModel, todo_id)
        if todo is None:
            raise KeyError("Todo not found")
        # Update fields (created_at is not modified)
        todo.title = payload.title
        todo.description = payload.description
        todo.completed = payload.completed
        db.add(todo)
        db.commit()
        db.refresh(todo)
        logger.info("Updated todo id=%s", todo_id)
        return todo
    except KeyError:
        db.rollback()
        logger.warning("Attempt to update non-existent todo id=%s", todo_id)
        raise
    except SQLAlchemyError as e:
        db.rollback()
        logger.error("Error updating todo id=%s: %s", todo_id, e)
        raise


def delete_todo(db: Session, todo_id: int) -> None:
    """
    Delete a todo by id. Raises KeyError if not found.
    """
    try:
        todo = db.get(TodoModel, todo_id)
        if todo is None:
            raise KeyError("Todo not found")
        db.delete(todo)
        db.commit()
        logger.info("Deleted todo id=%s", todo_id)
    except KeyError:
        db.rollback()
        logger.warning("Attempt to delete non-existent todo id=%s", todo_id)
        raise
    except SQLAlchemyError as e:
        db.rollback()
        logger.error("Error deleting todo id=%s: %s", todo_id, e)
        raise


# FastAPI app and routers
app = FastAPI(title="Todo API", version="1.0")


@app.on_event("startup")
def on_startup() -> None:
    """
    Startup event: ensure DB tables exist and log lifecycle event.
    """
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Application startup: database connected and tables ensured.")
    except SQLAlchemyError as e:
        logger.error("Startup DB initialization failed: %s", e)
        raise


@app.on_event("shutdown")
def on_shutdown() -> None:
    """
    Shutdown event: log lifecycle event.
    """
    logger.info("Application shutdown.")


@app.middleware("http")
async def add_request_logging(request: Request, call_next):
    """
    Middleware to log request lifecycle with optional request id from headers.
    """
    request_id = request.headers.get("X-Request-ID", "")
    logger.info('Request start method=%s path=%s request_id=%s', request.method, request.url.path, request_id)
    try:
        response = await call_next(request)
        logger.info('Request end path=%s status=%s request_id=%s', request.url.path, response.status_code, request_id)
        return response
    except Exception as exc:
        logger.exception("Unhandled exception for path=%s request_id=%s", request.url.path, request_id)
        raise


@app.get("/health")
def health(db: Session = Depends(get_db)) -> JSONResponse:
    """
    Health check. Returns 200 and current UTC time if the DB is reachable; otherwise 503.
    """
    try:
        # Simple read-only DB check
        _ = db.execute(select(1)).scalar_one_or_none()
        now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok", "time": now})
    except SQLAlchemyError as e:
        logger.error("Health check DB error: %s", e)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "reason": "db error"},
        )


@app.post("/todos", status_code=status.HTTP_201_CREATED, response_model=Todo)
def api_create_todo(payload: CreateTodo, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Create a new todo. Returns the created Todo with 201 status.
    """
    try:
        todo = create_todo(db, payload)
        return {
            "id": todo.id,
            "title": todo.title,
            "description": todo.description,
            "completed": todo.completed,
            "created_at": _format_created_at(todo.created_at),
        }
    except SQLAlchemyError:
        # Unexpected DB error
        logger.exception("Failed to create todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.get("/todos", response_model=List[Todo])
def api_list_todos(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """
    List all todos.
    """
    try:
        todos = list_todos(db)
        result = [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "completed": t.completed,
                "created_at": _format_created_at(t.created_at),
            }
            for t in todos
        ]
        return result
    except SQLAlchemyError:
        logger.exception("Failed to list todos due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.get("/todos/{todo_id}", response_model=Todo)
def api_get_todo(todo_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Get a single todo by id.
    """
    try:
        todo = get_todo(db, todo_id)
        if todo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
        return {
            "id": todo.id,
            "title": todo.title,
            "description": todo.description,
            "completed": todo.completed,
            "created_at": _format_created_at(todo.created_at),
        }
    except SQLAlchemyError:
        logger.exception("Failed to get todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.put("/todos/{todo_id}", response_model=Todo)
def api_update_todo(todo_id: int, payload: UpdateTodo, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Update an existing todo by id with full replacement semantics.
    """
    try:
        try:
            todo = update_todo(db, todo_id, payload)
        except KeyError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
        return {
            "id": todo.id,
            "title": todo.title,
            "description": todo.description,
            "completed": todo.completed,
            "created_at": _format_created_at(todo.created_at),
        }
    except SQLAlchemyError:
        logger.exception("Failed to update todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.delete("/todos/{todo_id}")
def api_delete_todo(todo_id: int, db: Session = Depends(get_db)) -> Dict[str, int]:
    """
    Delete a todo by id.
    """
    try:
        try:
            delete_todo(db, todo_id)
        except KeyError:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
        return {"deleted": todo_id}
    except SQLAlchemyError:
        logger.exception("Failed to delete todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")
```

```python
# test_app.py
"""
Pytest test suite for the Todo FastAPI application.

These tests exercise the API acceptance criteria:
- Create, list, retrieve, update, delete todos
- Validation errors for payloads
- Health endpoint success and simulated DB failure

Each test creates a fresh SQLite database file in a temporary directory via setting
DATABASE_URL before importing the application module to ensure isolation.
"""
import os
import tempfile
import json
from datetime import datetime
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

# Ensure DATABASE_URL is set before importing the app module to configure engine properly.
# We create a temp sqlite file for the test session.
@pytest.fixture(scope="module")
def temp_db_file() -> str:
    tmp = tempfile.NamedTemporaryFile(prefix="test_todos_", suffix=".db", delete=False)
    tmp.close()
    path = tmp.name
    yield path
    try:
        os.unlink(path)
    except OSError:
        pass


@pytest.fixture(scope="module")
def client(temp_db_file: str) -> Generator[TestClient, None, None]:
    """
    Create a TestClient with a fresh SQLite DB file. The env var must be set before importing the app.
    """
    os.environ["DATABASE_URL"] = f"sqlite:///{temp_db_file}"
    # Import app after setting env var
    import importlib

    app_module = importlib.import_module("app")
    importlib.reload(app_module)
    client = TestClient(app_module.app)
    yield client
    # Cleanup dependency overrides if any
    app_module.app.dependency_overrides.clear()


def _is_iso8601_z(s: str) -> bool:
    """
    Simple check that string is ISO8601 UTC ending with Z.
    """
    try:
        if not s.endswith("Z"):
            return False
        # Try parse without the trailing Z
        datetime.fromisoformat(s[:-1])
        return True
    except Exception:
        return False


def test_health_ok(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "time" in data
    assert _is_iso8601_z(data["time"])


def test_list_empty(client: TestClient):
    resp = client.get("/todos")
    assert resp.status_code == 200
    assert resp.json() == []


def test_create_todo_success_and_persistence(client: TestClient):
    payload = {"title": "Buy milk", "description": "2 liters", "completed": False}
    resp = client.post("/todos", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["id"] > 0
    assert data["title"] == payload["title"]
    assert data["description"] == payload["description"]
    assert data["completed"] == payload["completed"]
    assert _is_iso8601_z(data["created_at"])

    # Fetch by id
    todo_id = data["id"]
    get_resp = client.get(f"/todos/{todo_id}")
    assert get_resp.status_code == 200
    got = get_resp.json()
    assert got == data


def test_create_todo_validation_errors(client: TestClient):
    # Missing title
    resp = client.post("/todos", json={"description": "no title"})
    assert resp.status_code == 422

    # Title length 0
    resp = client.post("/todos", json={"title": "", "description": "x"})
    assert resp.status_code == 422

    # Title too long
    resp = client.post("/todos", json={"title": "a" * 201})
    assert resp.status_code == 422

    # Description too long
    resp = client.post("/todos", json={"title": "ok", "description": "x" * 1001})
    assert resp.status_code == 422


def test_list_multiple(client: TestClient):
    # Create multiple todos
    ids = []
    for i in range(3):
        resp = client.post("/todos", json={"title": f"Task {i}", "description": None})
        assert resp.status_code == 201
        ids.append(resp.json()["id"])

    resp = client.get("/todos")
    assert resp.status_code == 200
    data = resp.json()
    # At least the ones we created exist
    returned_ids = {t["id"] for t in data}
    for _id in ids:
        assert _id in returned_ids


def test_get_todo_not_found(client: TestClient):
    resp = client.get("/todos/999999")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Todo not found"}


def test_update_todo_success_and_created_at_unmodified(client: TestClient):
    # Create
    resp = client.post("/todos", json={"title": "Update me", "description": "before", "completed": False})
    assert resp.status_code == 201
    data = resp.json()
    todo_id = data["id"]
    created_at = data["created_at"]

    # Update
    update_payload = {"title": "Updated title", "description": "after", "completed": True}
    upd_resp = client.put(f"/todos/{todo_id}", json=update_payload)
    assert upd_resp.status_code == 200
    updated = upd_resp.json()
    assert updated["title"] == update_payload["title"]
    assert updated["description"] == update_payload["description"]
    assert updated["completed"] is True
    assert updated["created_at"] == created_at  # created_at must remain unchanged

    # Verify persisted
    get_resp = client.get(f"/todos/{todo_id}")
    assert get_resp.status_code == 200
    assert get_resp.json() == updated


def test_update_todo_not_found_and_validation(client: TestClient):
    # Not found
    resp = client.put("/todos/999999", json={"title": "t", "description": None, "completed": True})
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Todo not found"}

    # Validation error - missing completed
    # First create something to update
    r = client.post("/todos", json={"title": "Tmp", "description": None})
    tid = r.json()["id"]
    resp = client.put(f"/todos/{tid}", json={"title": "x"})  # missing completed
    assert resp.status_code == 422


def test_delete_todo_success_and_not_found_after(client: TestClient):
    # Create
    resp = client.post("/todos", json={"title": "ToDelete", "description": None})
    assert resp.status_code == 201
    tid = resp.json()["id"]

    # Delete
    del_resp = client.delete(f"/todos/{tid}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": tid}

    # Now not found
    get_resp = client.get(f"/todos/{tid}")
    assert get_resp.status_code == 404
    assert get_resp.json() == {"detail": "Todo not found"}


def test_delete_not_found(client: TestClient):
    resp = client.delete("/todos/999999")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Todo not found"}


def test_health_db_unavailable_simulated(client: TestClient):
    """
    Simulate DB failure by overriding the get_db dependency to yield a bad session
    that raises SQLAlchemyError on execute.
    """
    import importlib

    app_mod = importlib.import_module("app")
    # Define a fake session that raises on execute
    class BadSession:
        def execute(self, *args, **kwargs):
            raise SQLAlchemyError("Simulated DB failure")

    def bad_get_db():
        # generator dependency that yields the bad session
        yield BadSession()

    app_mod.app.dependency_overrides[app_mod.get_db] = bad_get_db
    try:
        resp = client.get("/health")
        assert resp.status_code == 503
        assert resp.json() == {"status": "unavailable", "reason": "db error"}
    finally:
        app_mod.app.dependency_overrides.pop(app_mod.get_db, None)
```

Implementation Notes
- Structure and Modularity:
  - The implementation follows the requested modular design (database/session management, models, schemas, CRUD functions, and FastAPI routes) but is provided in a single file (app.py) for ease of running and testing. This keeps separation of concerns while simplifying deployment in a single module. Extracting into separate files (app/db.py, app/models.py, etc.) is straightforward.
- Database:
  - SQLAlchemy ORM (declarative) is used with a session-per-request pattern via get_db dependency. The engine URL comes from the DATABASE_URL env var (default sqlite:///./todos.db).
  - On startup, Base.metadata.create_all(bind=engine) ensures the Todo table exists. For production schema migrations, Alembic is recommended.
- Sessions and Transactions:
  - SessionLocal uses expire_on_commit=False to allow returned ORM instances to be accessed after commit.
  - CRUD functions commit/rollback explicitly and log relevant events. The get_db dependency always closes sessions in a finally block to avoid leaks.
- Time handling:
  - created_at is set server-side with datetime.utcnow() and formatted as ISO 8601 UTC with a trailing 'Z' and no microseconds (e.g., 2026-08-05T12:34:56Z).
  - created_at is read-only and not modified on updates.
- Validation and Security:
  - Pydantic models enforce title and description length constraints. FastAPI handles 422 responses for invalid payloads.
  - SQLAlchemy ORM parameterization prevents SQL injection risks.
- Error handling:
  - 404 for missing todos ({"detail": "Todo not found"}), 201 for creation, 200 for successful operations, and 503 for health-check DB unavailability.
  - Unexpected DB errors are logged and returned as 500 Internal Server Error to the client.
- Logging:
  - Uses Python logging with JSON-like formatted messages and timestamps. Middleware logs request lifecycle events and includes an optional X-Request-ID header if present.
- Testing:
  - Tests use pytest and fastapi.testclient. The test suite sets DATABASE_URL to a temporary sqlite file before importing the app module to ensure isolation and persistence across requests.
  - Health check failure is simulated by overriding the get_db dependency to provide a session that raises SQLAlchemyError on execute.
- Extensibility:
  - The code is structured to make swapping SQLite for PostgreSQL straightforward by changing DATABASE_URL. Engine creation and session management are centralized, so production tuning (pooling, connect_args) can be added in a single place.
- Notes on Running:
  - To run the app: uvicorn app:app --host 0.0.0.0 --port 8000
  - To run tests: pytest test_app.py
  - Set DATABASE_URL env var to configure the DB (defaults to sqlite:///./todos.db).
- Files typically delivered in a full project:
  - requirements.txt (fastapi, uvicorn, sqlalchemy, pydantic, pytest)
  - README.md with run instructions and sample curl commands.
- SOLID & DRY:
  - Single responsibility functions (CRUD, formatting, DB creation). Reusable CRUD helpers facilitate maintenance.
- Error handling:
  - Specific exceptions (SQLAlchemyError, KeyError) are handled and logged.
```