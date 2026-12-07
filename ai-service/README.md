# BizPilot AI Service

An independent FastAPI service providing health checks and a read-only SQL business-intelligence foundation. It does not accept or execute model-generated SQL and does not provide AI-generated answers.

## Requirements

- Python 3.10 or newer

## Create an environment and install dependencies

From PowerShell:

```powershell
Set-Location C:\xampp\htdocs\bizpilot-ai\ai-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Dependencies are installed in the project-local virtual environment, not globally.

## Configure and run

The service reads settings from process environment variables. `.env.example` lists the supported names and contains no credentials. Configure the database with a dedicated MariaDB account granted `SELECT` access only. For example, in PowerShell:

```powershell
$env:SERVICE_NAME = "BizPilot AI Service"
$env:SERVICE_HOST = "127.0.0.1"
$env:SERVICE_PORT = "8001"
$env:LOG_LEVEL = "info"
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "3306"
$env:DB_NAME = "bizpilot_ai"
$env:DB_READONLY_USER = "<read-only database user>"
$env:DB_READONLY_PASSWORD = "<read-only database password>"
python -m app.main
```

Database credentials are never included in API responses or application logs. The SQL endpoint accepts only an approved query identifier; it does not accept SQL text or query parameters.

The service listens on `http://127.0.0.1:8001` by default. Health checks are available at:

- `GET /health`
- `GET /api/v1/health`
- `GET /api/v1/health/db` runs `SELECT 1` with the read-only account and returns `{"status": "ok" | "not_configured" | "unavailable"}` (HTTP 503 unless `ok`). It never returns driver errors or credentials.

The service refuses to start a database connection if `DB_READONLY_USER` or `DB_READONLY_PASSWORD` is empty, or if the user is `root`. Connections set `SESSION TRANSACTION READ ONLY` as defense in depth. Optional live tests (`tests/test_db_connection.py`) run only when both variables are set.

Both endpoints return the service status and configured service name. Interactive API documentation is available at `/docs`.

## Approved SQL queries

`POST /api/v1/sql/query` accepts a JSON body containing one `query_id`:

```json
{"query_id": "pending_invoices"}
```

Approved identifiers and status rules:

- `total_customers`: counts rows in `customers`.
- `pending_invoices`: counts invoices with `status = 'pending'` and no `paid_at`, and returns their summed amount.
- `overdue_invoices`: counts and sums unpaid invoices whose due date is before the current MariaDB date and whose status is `draft`, `pending`, or `overdue`.
- `completed_tasks`: counts tasks with `status = 'completed'`.
- `pending_tasks`: counts tasks with `status = 'todo'` or `status = 'in_progress'`.

The existing schema has no soft-delete columns, so no rows can be filtered by a deleted flag. Invoice amounts are aggregated as stored, matching the existing dashboard aggregate behavior.

Each successful response contains `query_id`, `data`, and `execution_status`. Unknown identifiers are rejected. The database connection module also provides `check_database_connection()` for a read-only `SELECT 1` connectivity check.

With the required database environment variables configured, check connectivity from the service directory without changing records:

```powershell
python -c "from app.db.connection import check_database_connection; print('connected' if check_database_connection() else 'unavailable')"
```

## Run tests

With the virtual environment active:

```powershell
python -m pytest
```

The SQLAlchemy/PyMySQL tests use mocked query results and do not require a live database.
