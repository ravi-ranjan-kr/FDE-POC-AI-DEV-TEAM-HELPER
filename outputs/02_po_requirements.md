## Functional Requirements
1. Endpoints
   1. GET /health
      - Returns 200 and JSON body {"status": "ok", "time": "<UTC ISO8601>"} when the app is reachable and can access the database (read-only check).
   2. POST /todos
      - Create a todo item.
      - Request body: JSON matching CreateTodo schema (see Data Models).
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
       - id: integer primary key, autoincrement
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
   - On startup, application will run a metadata.create_all() to ensure the Todo table exists (suitable for this simple app). If migrations are needed in the future, use Alembic (optional).
4. Input validation and errors
   - Use Pydantic models for request validation. FastAPI will return 422 for invalid payloads by default.
   - For missing todo id return 404 with JSON {"detail": "Todo not found"}.
   - Use correct HTTP status codes: 201 for creation, 200 for successful reads/updates/deletes, 404 for not found, 422 for validation errors.
5. Timestamps
   - created_at is set server-side when a todo is created using UTC timezone and ISO 8601 string (e.g., 2026-08-05T12:34:56Z).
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
- The response body must include id (integer > 0), title equal to request title, description matching request or null, completed matching request or false if omitted, and created_at present as an ISO 8601 UTC string ending with "Z".
- The todo must be persisted in the database (a subsequent GET /todos/{id} returns the same values).
- If title is missing or title length <1 or >200, response must be 422 with validation details.
- If description length >1000, response must be 422.

User Story: As a user, I want retrieve a list of todos so that I can view all my tasks.
- Given multiple todos exist, when GET /todos is called, then response status is 200 and body is an array containing all todos.
- Each element must match the Todo response schema: id, title, description (nullable), completed (bool), created_at (ISO 8601 UTC).
- If no todos exist, response is 200 with an empty JSON array [].

User Story: As a user, I want retrieve a single todo by id so that I can inspect details of one task.
- Given an existing todo id, when GET /todos/{id} is called, then response status is 200 and body contains the Todo matching that id.
- If the id does not exist, GET /todos/{id} returns 404 with body {"detail": "Todo not found"}.

User Story: As a user, I want update a todo so that I can mark tasks as completed or correct information.
- Given a valid PUT /todos/{id} with title, description (optional), completed (required bool), when id exists, response status is 200 and body contains updated Todo (created_at must remain unchanged).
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
   - Python 3.10+.
   - FastAPI for the web framework.
   - Uvicorn as the ASGI server for local development and production (recommendation: uvicorn --host 0.0.0.0 --port 8000 app:app).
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
     - main.py (FastAPI app, startup/shutdown events, include routers)
     - db.py (engine, SessionLocal, Base)
     - models.py (SQLAlchemy Todo model)
     - schemas.py (Pydantic models: CreateTodo, UpdateTodo, Todo)
     - crud.py (database access functions: create_todo, get_todo, list_todos, update_todo, delete_todo)
     - routers/
       - todos.py (API endpoints)
       - health.py
     - tests/ (unit/integration tests)
7. Error handling and HTTP codes
   - Use HTTPException from fastapi to raise 404 and other errors.
   - Let FastAPI handle 422 for Pydantic validation errors.
8. Transactions and session management
   - Each request that touches the DB must create a session via dependency, commit changes on successful POST/PUT/DELETE, rollback and close session on exceptions.
9. Time handling
   - Use datetime.datetime.utcnow() and append "Z" or use timezone-aware UTC. Ensure created_at stored is consistent and not localized to server locale.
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
13. Deliverables for handoff
    - Ready-to-run FastAPI app with described endpoints.
    - Requirements file (requirements.txt or pyproject.toml).
    - README.md with run instructions, env vars, and sample curl commands for each endpoint.
    - Basic test suite covering acceptance criteria.

If further detail is desired, I can produce:
- Example request/response JSON schemas per endpoint.
- Complete SQLAlchemy and Pydantic model code snippets.
- Example pytest test cases for each acceptance criterion.