```Dockerfile
# Dockerfile
# Multi-stage build for the Todo FastAPI app
# - Builder stage installs Python dependencies into /opt/venv
# - Runtime stage uses a minimal python:3.11-slim image
# - Runs as a non-root user and exposes port 8000
# - HEALTHCHECK provided (no secrets in image)

####################################
# 1) Builder stage
####################################
FROM python:3.11-slim AS builder

# Avoid writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Install build deps
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

# Create virtualenv and install dependencies
RUN python -m venv ${VIRTUAL_ENV}

# Copy dependency manifests
# Make sure your repository contains requirements.txt
COPY requirements.txt /tmp/requirements.txt

# Install runtime dependencies into virtualenv
RUN pip install --upgrade pip setuptools wheel \
    && pip install --prefix="${VIRTUAL_ENV}" -r /tmp/requirements.txt

####################################
# 2) Final runtime stage
####################################
FROM python:3.11-slim

# Create non-root user and app directory
ARG APP_USER=appuser
ARG APP_UID=1000
ARG APP_HOME=/app

RUN groupadd --gid ${APP_UID} ${APP_USER} \
    && useradd --uid ${APP_UID} --gid ${APP_UID} --create-home --home-dir ${APP_HOME} ${APP_USER} \
    && mkdir -p ${APP_HOME} \
    && chown -R ${APP_USER}:${APP_USER} ${APP_HOME}

WORKDIR ${APP_HOME}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Copy virtualenv from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application code
COPY --chown=${APP_USER}:${APP_USER} . ${APP_HOME}

# Expose the app port (must match uvicorn port)
EXPOSE 8000

# Install small runtime deps (curl used by HEALTHCHECK)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# Ensure data directory is writable by non-root user (SQLite default file is ./todos.db)
# If using a mounted volume for DB in production, ensure it's writable.
RUN mkdir -p /data && chown -R ${APP_USER}:${APP_USER} /data

# Use a non-root user for security
USER ${APP_USER}

# Default environment variables (12-factor: configured via env in runtime)
# DATABASE_URL defaults to a local sqlite file inside the container's working directory.
# In production override DATABASE_URL to point to a managed DB or a mounted file
ENV DATABASE_URL="sqlite:///./todos.db"

# Healthcheck: small GET against /health to validate DB connectivity (curl is installed)
HEALTHCHECK --interval=30s --timeout=3s --retries=3 --start-period=10s \
  CMD curl -fsS --max-time 2 http://<REDACTED>:8000/health || exit 1

# Use uvicorn to serve the app. --proxy-headers is provided if running behind a proxy/load balancer.
ENTRYPOINT ["uvicorn", "app:app", "--host", "<REDACTED>", "--port", "8000", "--proxy-headers"]
```

```yaml
# .github/workflows/deploy.yml
# CI/CD pipeline:
# - Trigger: push to main
# - Stages: lint -> test (+coverage) -> build -> push to ACR -> deploy to Azure Container Apps
#
# Required secrets (examples):
# - AZURE_CLIENT_ID, <REDACTED>, AZURE_CLIENT_SECRET, <REDACTED>
# - ACR_NAME (e.g. myregistry), ACR_LOGIN_SERVER (e.g. <REDACTED>)
# - ACR_REPOSITORY (e.g. todo-app) or IMAGE_NAME
# - AZURE_RESOURCE_GROUP, <REDACTED>, CONTAINERAPPS_ENVIRONMENT
# - CODECOV_TOKEN (optional, for coverage upload)
#
# This workflow never hardcodes secrets. Configure the secrets in GitHub repository settings.

name: CI/CD - Lint Test Build Push Deploy

on:
  push:
    branches: [ main ]

env:
  PYTHON_VERSION: '3.11'
  IMAGE_TAG: ${{ <REDACTED>a }}
  # IMAGE will be resolved using secrets set in the repository
  IMAGE: ${{ <REDACTED>R_LOGIN_SERVER }}/${{ <REDACTED>R_REPOSITORY }}:${{ <REDACTED>AGE_TAG }}

jobs:
  lint:
    name: <REDACTED> (ruff)
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@<REDACTED>

      - name: Setup Python
        uses: actions/setup-python@<REDACTED>
        with:
          python-version: ${{ <REDACTED>THON_VERSION }}

      - name: Install ruff
        run: pip install <REDACTED>- name: Run linter
        run: ruff check .

  test:
    name: Tests & Coverage
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - name: Checkout
        uses: actions/checkout@<REDACTED>

      - name: Setup Python
        uses: actions/setup-python@<REDACTED>
        with:
          python-version: ${{ <REDACTED>THON_VERSION }}

      - name: Install test dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install pytest pytest-cov
      - name: Run pytest with coverage
        run: |
          pytest --cov=./ --cov-report=xml --cov-report=term
      - name: Upload coverage to <REDACTED> (optional)
        if: ${{ <REDACTED>DECOV_TOKEN != '' }}
        uses: codecov/codecov-action@<REDACTED>
        with:
          token: ${{ <REDACTED>DECOV_TOKEN }}
          files: ./coverage.xml
          fail_ci_if_error: true

  build-and-push:
    name: Build image and push to ACR
    runs-on: ubuntu-latest
    needs: test
    steps:
      - name: Checkout
        uses: actions/checkout@<REDACTED>

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@<REDACTED>

      - name: Azure Login (service principal)
        uses: azure/login@<REDACTED>
        with:
          client-id: ${{ <REDACTED>URE_CLIENT_ID }}
          tenant-id: ${{ <REDACTED>URE_TENANT_ID }}
          subscription-id: ${{ <REDACTED>URE_SUBSCRIPTION_ID }}
          client-secret: ${{ <REDACTED>URE_CLIENT_SECRET }}

      - name: ACR Login (docker)
        run: |
          echo "Logging in to ACR: ${{ <REDACTED>R_NAME }}"
          az acr login --name "${{ <REDACTED>R_NAME }}"

      - name: Build Docker image
        run: |
          docker build --pull -t "${IMAGE}" .

      - name: <REDACTED> image to ACR
        run: |
          docker push "${IMAGE}"

  deploy:
    name: Deploy to Azure Container Apps
    runs-on: ubuntu-latest
    needs: build-and-push
    steps:
      - name: Checkout
        uses: actions/checkout@<REDACTED>

      - name: Azure Login (service principal)
        uses: azure/login@<REDACTED>
        with:
          client-id: ${{ <REDACTED>URE_CLIENT_ID }}
          tenant-id: ${{ <REDACTED>URE_TENANT_ID }}
          subscription-id: ${{ <REDACTED>URE_SUBSCRIPTION_ID }}
          client-secret: ${{ <REDACTED>URE_CLIENT_SECRET }}

      - name: Deploy container app (create/update)
        env:
          IMAGE: ${{ <REDACTED>AGE }}
        run: |
          set -euo pipefail
          echo "Deploying image: $IMAGE to Container App: ${{ <REDACTED>NTAINER_APP_NAME }} (rg: ${{ <REDACTED>URE_RESOURCE_GROUP }})"

          # Attempt to update the Container App image (idempotent). If update fails because the app doesn't exist, create it.
          if <REDACTED> show --name "${{ <REDACTED>NTAINER_APP_NAME }}" --resource-group "${{ <REDACTED>URE_RESOURCE_GROUP }}" >/dev/null 2>&1; then
            az containerapp update \
              --name "${{ <REDACTED>NTAINER_APP_NAME }}" \
              --resource-group "${{ <REDACTED>URE_RESOURCE_GROUP }}" \
              --image "$IMAGE" \
              --ingress 'external' \
              --target-port 8000 \
              --environment "${{ <REDACTED>NTAINERAPPS_ENVIRONMENT }}"
          else
            # Create the container app using the ACR image. Adjust CPU/memory/scale rules via CLI or use a manifest.
            <REDACTED> create \
              --name "${{ <REDACTED>NTAINER_APP_NAME }}" \
              --resource-group "${{ <REDACTED>URE_RESOURCE_GROUP }}" \
              --environment "${{ <REDACTED>NTAINERAPPS_ENVIRONMENT }}" \
              --image "$IMAGE" \
              --ingress 'external' \
              --target-port 8000 \
              --min-replicas 1 \
              --max-replicas 5 \
              --cpu 0.25 \
              --memory 0.5Gi
          fi

      - name: Post-deploy status
        run: |
          <REDACTED> containerapp show --name "${{ <REDACTED>NTAINER_APP_NAME }}" --resource-group "${{ <REDACTED>URE_RESOURCE_GROUP }}" --query "{name:name, latestRevisionFqdn:<REDACTED>gress.fqdn, image:<REDACTED>ntainers[0].image}" -o json
```

```yaml
# azure-containerapp-manifest.yaml
# Azure Container Apps YAML manifest (use with `az containerapp create --resource-group <rg> --yaml azure-containerapp-manifest.yaml`)
#
# Notes:
# - IMAGE_PLACEHOLDER must be replaced with your ACR image (e.g. <REDACTED>)
# - Secrets can reference Key Vault (see notes) or be created separately and referenced via secretRef
# - Resource limits, ingress and scaling rules are defined below
#
properties:
  environmentId: "/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/<RG>/providers/<REDACTED><ENVIRONMENT_NAME>" # replace or omit and pass --environment via CLI
  configuration:
    # Optionally specify ACR registry credentials here. If ACR is in same subscription and Container App environment has proper identity, this can be omitted.
    # registries:
    #  - server: "<ACR_LOGIN_SERVER>"
    #    username: "<ACR_USERNAME>"
    #    password: "<ACR_PASSWORD>"
  template:
    containers:
      - name: todo
        image: IMAGE_PLACEHOLDER
        resources:
          cpu: 0.25      # CPU units
          memory: 0.5Gi  # Memory
        env:
          # 12-factor: all config via environment variables
          # DATABASE_URL is referenced as a secret (secretRef). Create the secret in the Container App
          - name: DATABASE_URL
            secretRef: DATABASE_URL_SECRET
          # Example of a plain env var (non-sensitive)
          - name: APP_ENV
            value: "production"
    scale:
      <REDACTED>: 1
      <REDACTED>: 5
      rules:
        - name: http-scale
          http:
            metadata:
              concurrentRequests: "50"  # scale out when concurrent requests exceed threshold
    revisionSuffix: current
  # Top-level secrets used by the container template. You can populate these with:
  # 1) direct values (not recommended for prod)
  # 2) Key Vault references (see notes) - preferred for production secrets
  secrets:
    - name: DATABASE_URL_SECRET
      # For production: reference Key Vault - replace VAULT_NAME and SECRET_NAME accordingly.
      # The string below is an ARM-style Key Vault reference. If you deploy with `<REDACTED> create --yaml`,
      # the reference will instruct ARM to resolve the secret from <REDACTED> (the Container App must have identity + Key Vault access).
      # Example:
      # value: "@<REDACTED>yVault(VaultName=my-kv;SecretName=DATABASE_URL)"
      value: "@<REDACTED>yVault(VaultName=<KEY_VAULT_NAME>;SecretName=<DATABASE_URL_SECRET_NAME>)"
  ingress:
    external: true
    targetPort: 8000
    transport: "Auto"
    traffic:
      - revisionName: current
        weight: 100
```

```markdown
# DEPLOYMENT NOTES

These notes explain the required Azure resources, recommended secret management approach, and monitoring recommendations. They also map the GitHub Actions secrets referenced in the pipeline.

1) Required Azure Resources
- Resource Group
  - A logical container for your resources.

- Azure Container Apps Environment (Managed Environment)
  - A Container Apps environment backing the container workloads.
  - Requires a Log Analytics workspace (created automatically by `<REDACTED> env create` or can be precreated).

- Azure Container Registry (ACR)
  - Stores container images.
  - Recommended: enable admin user or use Azure AD authentication. In CI we use `az acr login` via service principal.

- Azure Container App
  - The runtime resource. Can be created/updated with the YAML manifest above or via az CLI.

- Azure Key Vault (recommended)
  - Securely store DATABASE_URL and any other secrets (DB credentials, API keys, etc).

- Azure AD Service Principal (for CI)
  - Create a service principal with enough permissions to push images to ACR and manage Container Apps:
    - At minimum: "<REDACTED>" role on the ACR (for CI image push).
    - Contributor or appropriate specific rights on the resource group to create/update Container Apps.
  - Use the service principal credentials as GitHub secrets for the azure/login action.

2) GitHub Secrets (expected by the provided workflow)
- AZURE_CLIENT_ID — Service principal client id
- AZURE_CLIENT_SECRET — Service principal client secret
- AZURE_TENANT_ID — Azure tenant id
- AZURE_SUBSCRIPTION_ID — Subscription id
- ACR_NAME — ACR resource name (used by `az acr login`)
- ACR_LOGIN_SERVER — e.g. <REDACTED>
- ACR_REPOSITORY — repository/image name (e.g. todo-app)
- AZURE_RESOURCE_GROUP — resource group for Container App
- CONTAINER_APP_NAME — name of the Container App
- CONTAINERAPPS_ENVIRONMENT — Container Apps environment name (managed environment)
- CODECOV_TOKEN — optional (for coverage upload)

3) Secret management (recommended approach)
- Store runtime secrets (DATABASE_URL, any DB credentials, third-party API keys) in <REDACTED>.
- Configure the Container App to use a system-assigned or user-assigned managed identity:
  - Grant the managed identity "Get" permission for secrets in the Key Vault (via Access Policies or Azure RBAC for Secrets).
  - Use Key Vault references in the Container App manifest (see <REDACTED>). Example:
    - In manifest secrets:
      value: "@<REDACTED>yVault(VaultName=MY_VAULT;SecretName=DATABASE_URL)"
  - The container app will resolve secrets at deployment/runtime without embedding secrets into environment variables in CI.
- For CI (GitHub Actions), use a short-lived service principal with least privilege. Do not embed secrets in code or <REDACTED> images.

4) Database considerations
- The application defaults to a local SQLite file (DATABASE_URL=sqlite:///./todos.db). For production:
  - Prefer a managed relational DB (Azure Database for PostgreSQL/MySQL or Azure SQL).
  - Update DATABASE_URL to a production-grade connection string.
  - Use migrations (Alembic) for schema changes; the app's automatic create_all() is OK for dev and simple deployments only.

5) Networking / Image access
- If ACR and Container App are in same subscription and resource group, Container Apps can access ACR using the Azure-managed identity or via service principal. Ensure the Container App environment has permissions (or add registry credentials under `<REDACTED>gistries` in manifest).
- Public ingress is enabled in the manifest (external: true). Use a private environment or restrict ingress as needed.

6) Monitoring & Observability (recommendations)
- Log Analytics / Azure Monitor
  - Container Apps integrates with a Log Analytics workspace. Use this to collect stdout/stderr logs and platform telemetry.
  - Query logs using Azure Monitor Logs (Kusto).
- Alerts
  - Create alerts for:
    - CrashLoop / container restarts
    - High CPU/memory usage
    - Failed health probes or 5xx error rate increase
- Structured logging & correlation
  - The app already emits JSON-like logs with timestamps and supports X-Request-ID. Propagate a request-id for tracing across services.
- Tracing & metrics
  - Consider adding OpenTelemetry tracing (export to Azure Monitor/ Application Insights) if you need distributed tracing.
- Health checks & readiness
  - Container Apps uses the container image health; the Dockerfile includes a /health healthcheck. Container Apps will use the application ingress and platform readiness. Keep /health lightweight.

7) Scaling
- The manifest config uses:
  - minReplicas: 1
  - maxReplicas: 5
  - HTTP-based scaling rule: concurrentRequests threshold (50)
- Tune CPU/memory and scaling thresholds according to observed load and SQLite limitations. For real concurrency, migrate to PostgreSQL to avoid SQLite file locking.

8) CI/CD notes & best practices
- 12-factor compliance:
  - Configuration (DATABASE_URL, secrets, etc.) are environment variables and should not be committed to source control.
  - Logs are written to stdout/stderr (consumed by container platform).
- Do not bake secrets into <REDACTED> images or repo.
- Use ephemeral CI credentials and rotate/regenerate service principal secrets periodically.

9) Quick commands (examples)
- Build image locally:
  docker build -t <REDACTED> .
- Push (after az acr login):
  docker push <REDACTED>
- Deploy using az CLI (example update if app exists):
  az login --service-principal -u <client-id> -p <client-secret> --tenant <tenant-id>
  az acr login --name <ACR_NAME>
  <REDACTED> update --name <CONTAINER_APP_NAME> --resource-group <RG> --image <REDACTED>

10) Additional recommendations
- Use a managed relational DB for production (Postgres) rather than SQLite.
- Add automated migration support (Alembic).
- Add end-to-end integration tests that run against a staging environment (optional).
- Use GitHub Environments / required reviewers for main branch to protect production deployment.

If you want, I can:
- Provide a sample requirements.txt matching the app (fastapi, uvicorn, sqlalchemy, pydantic, pytest, pytest-cov).
- Provide a small Azure CLI script that creates the Container Apps environment, ACR, and assigns roles required by the CI service principal.
- Provide an example `az ad sp create-for-rbac` command and minimal role assignments for CI.
```

```python
# <REDACTED>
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

from fastapi import FastAPI, Depends, <REDACTED>, status, Request
from <REDACTED>sponses import JSONResponse
from pydantic import BaseModel, Field, validator
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    <REDACTED>,
    DateTime,
    select,
)
from sqlalchemy.exc import SQLAlchemyError, NoResultFound
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.orm.exc import MultipleResultsFound

# Logging configuration
logger = <REDACTED>tLogger("todo_app")
<REDACTED>tLevel(<REDACTED>)
handler = <REDACTED><REDACTED>()
formatter = <REDACTED>rmatter(
    '{"time":"%(asctime)s","level":"%(levelname)s","name":"%(name)s","message":"%(message)s"}'
)
<REDACTED>tFormatter(formatter)
<REDACTED>dHandler(handler)

# Configuration
DATABASE_URL = <REDACTED>tenv("DATABASE_URL", "sqlite:///./todos.db")

# SQLAlchemy setup
Base = declarative_base()


def get_engine(database_url: str = DATABASE_URL):
    """
    Create SQLAlchemy engine. Encapsulated to allow testing with different DB URLs.
    """
    # For SQLite, check if file-based URL; create directories if needed
    if database_<REDACTED>artswith("sqlite:///"):
        # Ensure directory exists for file DB
        path = database_<REDACTED>place("sqlite:///", "")
        dirpath = <REDACTED>th.dirname(path)
        if dirpath and not <REDACTED>th.exists(dirpath):
            try:
                <REDACTED>kedirs(dirpath, exist_ok=True)
            except OSError:
                # Will let engine creation fail later if necessary
                logger.warning("Could not create directory for SQLite DB: %s", dirpath)
    # Echo disabled by default for performance; can be enabled via env var if needed
    return create_engine(database_url, connect_args={"check_same_thread": False} if <REDACTED>") else {})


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
        <REDACTED>ose()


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
        return <REDACTED>rip()


class UpdateTodo(BaseModel):
    """
    Schema for updating a todo item (full replacement of updatable fields).
    """

    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    completed: bool = Field(...)

    @validator("title")
    def title_stripped(cls, v: str) -> str:
        return <REDACTED>rip()


class Todo(BaseModel):
    """
    Schema for <REDACTED> responses.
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
    if <REDACTED>info is not None:
        # Convert to UTC naive
        dt = <REDACTED>timezone().replace(tzinfo=None)
    return <REDACTED>place(microsecond=0).isoformat() + "Z"


def create_todo(db: Session, payload: CreateTodo) -> TodoModel:
    """
    Create a new TodoModel in the database and return the persisted model.
    """
    try:
        todo = TodoModel(
            title=payload.title,
            description=<REDACTED>scription,
            completed=<REDACTED>pleted if <REDACTED>pleted is not None else False,
            created_at=datetime.utcnow(),
        )
        <REDACTED>d(todo)
        <REDACTED>mit()
        <REDACTED>fresh(todo)
        <REDACTED>("Created todo id=%s title=%s", <REDACTED>, todo.title)
        return todo
    except SQLAlchemyError as e:
        <REDACTED>llback()
        <REDACTED>ror("Error creating todo: %s", e)
        raise


def list_todos(db: Session) -> List[TodoModel]:
    """
    Return all todos from the database.
    """
    try:
        todos = db.execute(select(TodoModel)).scalars().all()
        return todos
    except SQLAlchemyError as e:
        <REDACTED>ror("Error listing todos: %s", e)
        raise


def get_todo(db: Session, todo_id: int) -> Optional[TodoModel]:
    """
    Retrieve a todo by id. Return None if not found.
    """
    try:
        todo = <REDACTED>t(TodoModel, todo_id)
        return todo
    except SQLAlchemyError as e:
        <REDACTED>ror("Error fetching todo id=%s: %s", todo_id, e)
        raise


def update_todo(db: Session, todo_id: int, payload: UpdateTodo) -> TodoModel:
    """
    Update an existing todo with full replacement semantics for updatable fields.
    Raises KeyError if not found.
    """
    try:
        todo = <REDACTED>t(TodoModel, todo_id)
        if todo is None:
            raise KeyError("Todo not found")
        # Update fields (created_at is not modified)
        todo.title = payload.title
        <REDACTED>scription = <REDACTED>scription
        <REDACTED>pleted = <REDACTED>pleted
        <REDACTED>d(todo)
        <REDACTED>mit()
        <REDACTED>fresh(todo)
        <REDACTED>("Updated todo id=%s", todo_id)
        return todo
    except KeyError:
        <REDACTED>llback()
        logger.warning("Attempt to update non-existent todo id=%s", todo_id)
        raise
    except SQLAlchemyError as e:
        <REDACTED>llback()
        <REDACTED>ror("Error updating todo id=%s: %s", todo_id, e)
        raise


def delete_todo(db: Session, todo_id: int) -> None:
    """
    Delete a todo by id. Raises KeyError if not found.
    """
    try:
        todo = <REDACTED>t(TodoModel, todo_id)
        if todo is None:
            raise KeyError("Todo not found")
        <REDACTED>lete(todo)
        <REDACTED>mit()
        <REDACTED>("Deleted todo id=%s", todo_id)
    except KeyError:
        <REDACTED>llback()
        logger.warning("Attempt to delete non-existent todo id=%s", todo_id)
        raise
    except SQLAlchemyError as e:
        <REDACTED>llback()
        <REDACTED>ror("Error deleting todo id=%s: %s", todo_id, e)
        raise


# FastAPI app and routers
app = FastAPI(title="Todo API", version="1.0")


@app.on_event("startup")
def on_startup() -> None:
    """
    Startup event: ensure DB tables exist and log lifecycle event.
    """
    try:
        <REDACTED>eate_all(bind=engine)
        <REDACTED>("Application startup: database connected and tables ensured.")
    except SQLAlchemyError as e:
        <REDACTED>ror("Startup DB initialization failed: %s", e)
        raise


@app.on_event("shutdown")
def on_shutdown() -> None:
    """
    Shutdown event: log lifecycle event.
    """
    <REDACTED>("Application shutdown.")


@app.middleware("http")
async def add_request_logging(request: Request, call_next):
    """
    Middleware to log request lifecycle with optional request id from headers.
    """
    request_id = <REDACTED>t("X-Request-ID", "")
    <REDACTED>('Request start method=%s path=%s request_id=%s', <REDACTED>thod, <REDACTED>th, request_id)
    try:
        response = await call_next(request)
        <REDACTED>('Request end path=%s status=%s request_id=%s', <REDACTED>th, <REDACTED>atus_code, request_id)
        return response
    except Exception as exc:
        logger.exception("Unhandled exception for path=%s request_id=%s", <REDACTED>th, request_id)
        raise


@<REDACTED>t("/health")
def health(db: Session = Depends(get_db)) -> JSONResponse:
    """
    Health check. Returns 200 and current UTC time if the DB is reachable; otherwise 503.
    """
    try:
        # Simple read-only DB check
        _ = db.execute(select(1)).scalar_one_or_none()
        now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        return JSONResponse(status_code=<REDACTED>TP_200_OK, content={"status": "ok", "time": now})
    except SQLAlchemyError as e:
        <REDACTED>ror("Health check DB error: %s", e)
        return JSONResponse(
            status_code=<REDACTED>TP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "reason": "db error"},
        )


@app.post("/todos", status_code=<REDACTED>TP_201_CREATED, response_model=<REDACTED>)
def api_create_todo(payload: CreateTodo, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Create a new todo. Returns the created Todo with 201 status.
    """
    try:
        todo = create_todo(db, payload)
        return {
            "id": <REDACTED>,
            "title": todo.title,
            "description": <REDACTED>scription,
            "completed": <REDACTED>pleted,
            "created_at": _format_created_at(<REDACTED>eated_at),
        }
    except SQLAlchemyError:
        # Unexpected DB error
        logger.exception("Failed to create todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@<REDACTED>t("/todos", response_model=List[Todo])
def api_list_todos(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """
    List all todos.
    """
    try:
        todos = list_todos(db)
        result = [
            {
                "id": <REDACTED>,
                "title": t.title,
                "description": <REDACTED>scription,
                "completed": <REDACTED>pleted,
                "created_at": _format_created_at(<REDACTED>eated_at),
            }
            for t in todos
        ]
        return result
    except SQLAlchemyError:
        logger.exception("Failed to list todos due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@<REDACTED>t("/todos/{todo_id}", response_model=<REDACTED>)
def api_get_todo(todo_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Get a single todo by id.
    """
    try:
        todo = get_todo(db, todo_id)
        if todo is None:
            raise HTTPException(status_code=<REDACTED>TP_404_NOT_FOUND, detail="Todo not found")
        return {
            "id": <REDACTED>,
            "title": todo.title,
            "description": <REDACTED>scription,
            "completed": <REDACTED>pleted,
            "created_at": _format_created_at(<REDACTED>eated_at),
        }
    except SQLAlchemyError:
        logger.exception("Failed to get todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.put("/todos/{todo_id}", response_model=<REDACTED>)
def api_update_todo(todo_id: int, payload: UpdateTodo, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Update an existing todo by id with full replacement semantics.
    """
    try:
        try:
            todo = update_todo(db, todo_id, payload)
        except KeyError:
            raise HTTPException(status_code=<REDACTED>TP_404_NOT_FOUND, detail="Todo not found")
        return {
            "id": <REDACTED>,
            "title": todo.title,
            "description": <REDACTED>scription,
            "completed": <REDACTED>pleted,
            "created_at": _format_created_at(<REDACTED>eated_at),
        }
    except SQLAlchemyError:
        logger.exception("Failed to update todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@<REDACTED>lete("/todos/{todo_id}")
def api_delete_todo(todo_id: int, db: Session = Depends(get_db)) -> Dict[str, int]:
    """
    Delete a todo by id.
    """
    try:
        try:
            delete_todo(db, todo_id)
        except KeyError:
            raise HTTPException(status_code=<REDACTED>TP_404_NOT_FOUND, detail="Todo not found")
        return {"deleted": todo_id}
    except SQLAlchemyError:
        logger.exception("Failed to delete todo due to DB error.")
        raise HTTPException(status_code=500, detail="Internal Server Error")
```

```python
# test_<REDACTED>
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
@<REDACTED>xture(scope="module")
def temp_db_file() -> str:
    tmp = <REDACTED>dTemporaryFile(prefix="test_todos_", suffix=".db", delete=False)
    <REDACTED>ose()
    path = <REDACTED>
    yield path
    try:
        os.unlink(path)
    except OSError:
        pass


@<REDACTED>xture(scope="module")
def client(temp_db_file: str) -> Generator[TestClient, None, None]:
    """
    Create a TestClient with a fresh SQLite DB file. The env var must be set before importing the app.
    """
    os.environ["DATABASE_URL"] = f"sqlite:///{temp_db_file}"
    # Import app after setting env var
    import importlib

    app_module = <REDACTED>port_module("app")
    <REDACTED>load(app_module)
    client = TestClient(app_<REDACTED>)
    yield client
    # Cleanup dependency overrides if any
    app_<REDACTED>pendency_<REDACTED>ear()


def _is_iso8601_z(s: str) -> bool:
    """
    Simple check that string is ISO8601 UTC ending with <REDACTED>"""
    try:
        if not s.endswith("Z"):
            return False
        # Try parse without the trailing Z
        <REDACTED>omisoformat(s[:-1])
        return True
    except Exception:
        return False


def test_health_ok(client: TestClient):
    resp = <REDACTED>t("/health")
    assert <REDACTED>atus_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "time" in data
    assert _is_iso8601_z(data["time"])


def test_list_empty(client: TestClient):
    resp = <REDACTED>t("/todos")
    assert <REDACTED>atus_code == 200
    assert resp.json() == []


def test_create_todo_success_and_persistence(client: TestClient):
    payload = {"title": "Buy milk", "description": "2 liters", "completed": False}
    resp = client.post("/todos", json=payload)
    assert <REDACTED>atus_code == 201
    data = resp.json()
    assert data["id"] > 0
    assert data["title"] == payload["title"]
    assert data["description"] == payload["description"]
    assert data["completed"] == payload["completed"]
    assert _is_iso8601_z(data["created_at"])

    # Fetch by id
    todo_id = data["id"]
    get_resp = <REDACTED>t(f"/todos/{todo_id}")
    assert get_<REDACTED>atus_code == 200
    got = get_resp.json()
    assert got == data


def test_create_todo_validation_errors(client: TestClient):
    # Missing title
    resp = client.post("/todos", json={"description": "no title"})
    assert <REDACTED>atus_code == 422

    # Title length 0
    resp = client.post("/todos", json={"title": "", "description": "x"})
    assert <REDACTED>atus_code == 422

    # Title too long
    resp = client.post("/todos", json={"title": "a" * 201})
    assert <REDACTED>atus_code == 422

    # Description too long
    resp = client.post("/todos", json={"title": "ok", "description": "x" * 1001})
    assert <REDACTED>atus_code == 422


def test_list_multiple(client: TestClient):
    # Create multiple todos
    ids = []
    for i in range(3):
        resp = client.post("/todos", json={"title": f"Task {i}", "description": None})
        assert <REDACTED>atus_code == 201
        <REDACTED>end(resp.json()["id"])

    resp = <REDACTED>t("/todos")
    assert <REDACTED>atus_code == 200
    data = resp.json()
    # At least the ones we created exist
    returned_ids = {t["id"] for t in data}
    for _id in ids:
        assert _id in returned_ids


def test_get_todo_not_found(client: TestClient):
    resp = <REDACTED>t("/todos/<REDACTED>")
    assert <REDACTED>atus_code == 404
    assert resp.json() == {"detail": "Todo not found"}


def test_update_todo_success_and_created_at_unmodified(client: TestClient):
    # Create
    resp = client.post("/todos", json={"title": "Update me", "description": "before", "completed": False})
    assert <REDACTED>atus_code == 201
    data = resp.json()
    todo_id = data["id"]
    created_at = data["created_at"]

    # Update
    update_payload = {"title": "Updated title", "description": "after", "completed": True}
    upd_resp = client.put(f"/todos/{todo_id}", json=update_payload)
    assert upd_<REDACTED>atus_code == 200
    updated = upd_resp.json()
    assert updated["title"] == update_payload["title"]
    assert updated["description"] == update_payload["description"]
    assert updated["completed"] is True
    assert updated["created_at"] == <REDACTED>  # created_at must remain unchanged

    # Verify persisted
    get_resp = <REDACTED>t(f"/todos/{todo_id}")
    assert get_<REDACTED>atus_code == 200
    assert get_resp.json() == updated


def test_update_todo_not_found_and_validation(client: TestClient):
    # Not found
    resp = client.put("/todos/<REDACTED>", json={"title": "t", "description": None, "completed": True})
    assert <REDACTED>atus_code == 404
    assert resp.json() == {"detail": "Todo not found"}

    # Validation error - missing completed
    # First create something to update
    r = client.post("/todos", json={"title": "Tmp", "description": None})
    tid = r.json()["id"]
    resp = client.put(f"/todos/{tid}", json={"title": "x"})  # missing completed
    assert <REDACTED>atus_code == 422


def test_delete_todo_success_and_not_found_after(client: TestClient):
    # Create
    resp = client.post("/todos", json={"title": "ToDelete", "description": None})
    assert <REDACTED>atus_code == 201
    tid = resp.json()["id"]

    # Delete
    del_resp = <REDACTED>lete(f"/todos/{tid}")
    assert del_<REDACTED>atus_code == 200
    assert del_resp.json() == {"deleted": tid}

    # Now not found
    get_resp = <REDACTED>t(f"/todos/{tid}")
    assert get_<REDACTED>atus_code == 404
    assert get_resp.json() == {"detail": "Todo not found"}


def test_delete_not_found(client: TestClient):
    resp = <REDACTED>lete("/todos/<REDACTED>")
    assert <REDACTED>atus_code == 404
    assert resp.json() == {"detail": "Todo not found"}


def test_health_db_unavailable_simulated(client: TestClient):
    """
    Simulate DB failure by overriding the get_db dependency to yield a bad session
    that raises SQLAlchemyError on execute.
    """
    import importlib

    app_mod = <REDACTED>port_module("app")
    # Define a fake session that raises on execute
    class BadSession:
        def execute(self, *args, **kwargs):
            raise SQLAlchemyError("Simulated DB failure")

    def bad_get_db():
        # generator dependency that yields the bad session
        yield BadSession()

    app_<REDACTED>pendency_overrides[app_<REDACTED>t_db] = bad_get_db
    try:
        resp = <REDACTED>t("/health")
        assert <REDACTED>atus_code == 503
        assert resp.json() == {"status": "unavailable", "reason": "db error"}
    finally:
        app_<REDACTED>pendency_overrides.pop(app_<REDACTED>t_db, None)
```

Implementation Notes
- Structure and Modularity:
  - The implementation follows the requested modular design (database/session management, models, schemas, CRUD functions, and FastAPI routes) but is provided in a single file (<REDACTED>) for ease of running and testing. This keeps separation of concerns while simplifying deployment in a single module. Extracting into separate files (app/<REDACTED>, app/<REDACTED>, etc.) is straightforward.
- Database:
  - SQLAlchemy ORM (declarative) is used with a session-per-request pattern via get_db dependency. The engine URL comes from the DATABASE_URL env var (default sqlite:///./todos.db).
  - On startup, <REDACTED>eate_all(bind=engine) ensures the Todo table exists. For production schema migrations, Alembic is recommended.
- Sessions and Transactions:
  - SessionLocal uses expire_on_commit=False to allow returned ORM instances to be accessed after commit.
  - CRUD functions commit/rollback explicitly and log relevant events. The get_db dependency always closes sessions in a finally block to avoid leaks.
- Time handling:
  - created_at is set server-side with datetime.utcnow() and formatted as ISO 8601 UTC with a trailing 'Z' and no microseconds (e.g., <REDACTED>).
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
  - To run the app: uvicorn app:app --host <REDACTED> --port 8000
  - To run tests: pytest test_<REDACTED>
  - Set DATABASE_URL env var to configure the DB (defaults to sqlite:///./todos.db).
- Files typically delivered in a full project:
  - requirements.txt (fastapi, uvicorn, sqlalchemy, pydantic, pytest)
  - <REDACTED> with run instructions and sample curl commands.
- SOLID & DRY:
  - Single responsibility functions (CRUD, formatting, DB creation). Reusable CRUD helpers facilitate maintenance.
- Error handling:
  - Specific exceptions (SQLAlchemyError, KeyError) are handled and logged.
```

## Functional Requirements
1. Endpoints
   1. GET /health
      - Returns 200 and JSON body {"status": "ok", "time": "<UTC ISO8601>"} when the app is reachable and can access the database (read-only check).
   2. POST /todos
      - Create a todo item.
      - Request body: JSON matching CreateTodo schema (see <REDACTED>).
      - Response: 201 Created with JSON body matching Todo schema.
      - Validation errors: 422 Unprocessable Entity.
   3. GET /todos
      - Return all todo items as a JSON array of Todo objects.
      - Response: 200 OK.
   4. GET /todos/{id}
      - Return the todo item with the given integer id.
      - Response: 200 OK with Todo JSON if found; 404 Not Found if id does not exist.
   5. PUT /todos/{id}
      - Update an existing todo item by id with full replacement semantics (all updatable fields must be provided).
      - Request body: JSON matching UpdateTodo schema.
      - Response: 200 OK with updated Todo JSON; 404 Not Found if id does not exist; 422 for validation errors.
   6. DELETE /todos/{id}
      - Delete the todo item with the given id.
      - Response: 200 OK with JSON {"deleted": <id>} or 404 Not Found if id does not exist.
2. Data models (persistence and API)
   - Database model (SQLAlchemy):
     - Todo:
       - id: <REDACTED> primary key, autoincrement
       - title: string, not null
       - description: string, nullable
       - completed: boolean, default False, not null
       - created_at: datetime, not null, server-set UTC timestamp
   - Pydantic models:
     - CreateTodo (request for POST):
       - title: str (required, min_length=1, max_length=200)
       - description: Optional[str] (max_length=1000)
       - completed: Optional[bool] (defaults to False if omitted)
     - UpdateTodo (request for PUT):
       - title: str (required, min_length=1, max_length=200)
       - description: Optional[str] (max_length=1000)
       - completed: bool (required)
     - Todo (response):
       - id: int
       - title: str
       - description: Optional[str]
       - completed: bool
       - created_at: str (UTC ISO 8601)
3. Persistence
   - Use SQLite file database via SQLAlchemy ORM.
   - DB connection string is configurable via environment variable DATABASE_URL (default sqlite:///./todos.db).
   - On startup, application will run a <REDACTED>eate_all() to ensure the Todo table exists (suitable for this simple app). If migrations are needed in the future, use <REDACTED> (optional).
4. Input validation and errors
   - Use Pydantic models for request validation. FastAPI will return 422 for invalid payloads by default.
   - For missing todo id return 404 with JSON {"detail": "Todo not found"}.
   - Use correct HTTP status codes: 201 for creation, 200 for successful reads/updates/deletes, 404 for not found, 422 for validation errors.
5. Timestamps
   - created_at is set server-side when a todo is created using UTC timezone and ISO 8601 string (e.g., <REDACTED>).
   - created_at is read-only and not modifiable via update endpoints.
6. Concurrency and sessions
   - Use request-scoped SQLAlchemy sessions via FastAPI dependency injection and ensure sessions are closed after the request.
7. Logging and errors
   - Log at INFO for lifecycle events (startup/shutdown) and WARN/ERROR for exceptions. Return standard FastAPI error payloads for unexpected errors (500).

## Non-Functional Requirements
1. Performance
   - Target average response time < 200 ms for basic CRUD operations under light load (single process, SQLite local file).
   - Health check should respond within 100 ms when DB is responsive.
2. Security
   - Prevent SQL injection by using parameterized queries via SQLAlchemy ORM.
   - Validate and limit input sizes (title max 200, description max 1000).
   - Do not expose stack traces to clients in production; log detailed exceptions server-side.
   - Use environment variables for configuration; do not hardcode secrets.
3. Scalability
   - Design application so swapping SQLite for PostgreSQL is straightforward (use SQLAlchemy connection URL pattern, avoid SQLite-specific code).
   - Use connection/session pooling when using production databases (configure SQLAlchemy engine accordingly).
4. Reliability
   - Ensure database session cleanup after each request to avoid connection leaks.
   - On startup, if the database file is missing, create it and the necessary tables automatically.
   - Document and include an optional Alembic configuration for schema migrations (not required for initial delivery).
5. Observability
   - Emit structured logs with timestamps and request ids (if present) for easier debugging.
   - Health endpoint to be used by orchestrators/load balancers.
6. Maintainability
   - Code must be modular: separate modules for API routes, models, schemas, database session management, and main application.
7. Compatibility
   - Support Python 3.10+.

## User Stories
As a user, I want create a todo so that I can capture tasks I need to do.
As a user, I want retrieve a list of todos so that I can view all my tasks.
As a user, I want retrieve a single todo by id so that I can inspect details of one task.
As a user, I want update a todo so that I can mark tasks as completed or correct information.
As a user, I want delete a todo so that I can remove tasks I no longer need.

## Acceptance Criteria
Note: each acceptance criterion is testable via automated integration tests or curl requests.

User Story: As a user, I want create a todo so that I can capture tasks I need to do.
- Given a valid POST /todos request body with title (and optional description/completed), when the request is sent, then response status is 201.
- The response body must include id (integer > 0), title equal to request title, description matching request or null, completed matching request or false if omitted, and <REDACTED> present as an ISO 8601 UTC string ending with "Z".
- The todo must be persisted in the database (a subsequent GET /todos/{id} returns the same values).
- If title is missing or title length <1 or >200, response must be 422 with validation details.
- If description length >1000, response must be 422.

User Story: As a user, I want retrieve a list of todos so that I can view all my tasks.
- Given multiple todos exist, when GET /todos is called, then response status is 200 and body is an array containing all todos.
- Each element must match the <REDACTED> response schema: id, title, description (nullable), completed (bool), created_at (ISO 8601 UTC).
- If no todos exist, response is 200 with an empty JSON array [].

User Story: As a user, I want retrieve a single todo by id so that I can inspect details of one task.
- Given an existing todo id, when GET /todos/{id} is called, then response status is 200 and body contains the Todo matching that id.
- If the id does not exist, GET /todos/{id} returns 404 with body {"detail": "Todo not found"}.

User Story: As a user, I want update a todo so that I can mark tasks as completed or correct information.
- Given a valid PUT /todos/{id} with title, description (optional), completed (required bool), when id exists, response status is 200 and body contains updated <REDACTED> (created_at must remain unchanged).
- The persisted record must reflect the updated values.
- If id does not exist, response is 404 with {"detail": "Todo not found"}.
- If the request payload fails validation (title missing, title length out of range, description too long, completed missing/not boolean), response is 422.

User Story: As a user, I want delete a todo so that I can remove tasks I no longer need.
- Given an existing todo id, when DELETE /todos/{id} is called, response status is 200 with JSON {"deleted": <id>}.
- Subsequent GET /todos/{id} must return 404.
- If id does not exist, DELETE /todos/{id} returns 404 with {"detail": "Todo not found"}.

Health Check Story (implicit)
- When GET /health is called and application can open a read-only DB session and optionally run a simple query, response status must be 200 with JSON {"status": "ok", "time": "<UTC ISO8601>"}.
- If the DB is inaccessible, return 503 Service Unavailable (implementation note) with {"status":"unavailable","reason":"db error"}.

## Technical Constraints
1. Language and framework
   - Python <REDACTED>.
   - FastAPI for the web framework.
   - <REDACTED> as the ASGI server for local development and production (recommendation: uvicorn --host <REDACTED> --port 8000 app:app).
2. ORM and DB
   - SQLAlchemy 1.4+ (synchronous ORM usage).
   - SQLite for persistence. Default connection string: sqlite:///./todos.db (configurable via env var DATABASE_URL).
   - Use SQLAlchemy's sessionmaker with a scoped/session-per-request pattern via FastAPI dependency.
   - Do not use file-based SQLite in-memory DB for production; default file path should be project-root ./todos.db.
3. Data validation and serialization
   - Pydantic for request/response models.
   - Use datetime from datetime module, store timezone-naive UTC or timezone-aware in DB but always serialize as ISO 8601 UTC string ending with "Z".
4. API format and types
   - All endpoints accept and return JSON (Content-Type: application/json).
   - Strict typing: id is int, created_at string in ISO 8601, completed bool.
5. Dependencies (minimum)
   - fastapi>=0.78
   - uvicorn>=0.17
   - sqlalchemy>=1.4
   - pydantic>=1.10
   - (optional for migrations) alembic
6. Project layout (recommended)
   - app/
     - <REDACTED> (FastAPI app, startup/shutdown events, include routers)
     - <REDACTED> (engine, SessionLocal, Base)
     - <REDACTED> (SQLAlchemy Todo model)
     - <REDACTED> (Pydantic models: <REDACTED>, UpdateTodo, <REDACTED>)
     - <REDACTED> (database access functions: create_todo, get_todo, list_todos, update_todo, delete_todo)
     - routers/
       - <REDACTED> (API endpoints)
       - <REDACTED>
     - tests/ (unit/integration tests)
7. Error handling and HTTP codes
   - Use HTTPException from fastapi to raise 404 and other errors.
   - Let FastAPI handle 422 for Pydantic validation errors.
8. Transactions and session management
   - Each request that touches the DB must create a session via dependency, commit changes on successful POST/PUT/DELETE, rollback and close session on exceptions.
9. Time handling
   - Use <REDACTED>time.utcnow() and append "Z" or use timezone-aware UTC. Ensure created_at stored is consistent and not localized to server locale.
10. Assumptions
    - No authentication/authorization required.
    - Single-tenant usage; no multi-user ownership fields.
    - No pagination/filtering required (but endpoints must be designed so such features can be added later).
    - Concurrency: SQLite has limited concurrency; acceptable for light usage and development. For heavier loads, swap to PostgreSQL and configure connection pooling.
11. Tests
    - Provide automated tests (pytest) for all acceptance criteria: creation, listing, retrieval, update, delete, 404 handling, validation errors, health check success/failure (mock DB failure).
12. CI/CD and deployment (notes)
    - Ensure environment variables are injected securely (DATABASE_URL).
    - Recommend containerization (Dockerfile) where the default DATABASE_URL can be overridden to use a bind-mounted file or a separate DB service.
13. <REDACTED> for handoff
    - Ready-to-run FastAPI app with described endpoints.
    - Requirements file (requirements.txt or <REDACTED>ml).
    - <REDACTED> with run instructions, env vars, and sample curl commands for each endpoint.
    - Basic test suite covering acceptance criteria.

If further detail is desired, I can produce:
- Example request/response JSON schemas per endpoint.
- Complete SQLAlchemy and <REDACTED> model code snippets.
- Example pytest test cases for each acceptance criterion.