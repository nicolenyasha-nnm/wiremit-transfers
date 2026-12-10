# Wiremit Transfers Service

First version of Wiremit's USD transfers service, built for the Graduate Trainee (Engineering) take-home practical.

## Focus & Engineering Choices

I chose to focus primarily on **Backend** engineering:
- **Exact monetary arithmetic**: `app/fees.py` uses Python's `Decimal` with `ROUND_HALF_UP` to 2 decimal places instead of binary `float`, preventing rounding drift on fee and total calculations.
- **Strict input validation & clear error codes**: All validation errors (including malformed JSON bodies and missing fields) return HTTP `400` with a clear `detail` message, missing resources return `404`, and invalid state transitions (`PATCH /transfers/{id}/cancel` on non-`PENDING` transfers) return `409`.
- **Idempotency keys**: `POST /transfers` supports an optional `Idempotency-Key` header so retried client requests safely return the original transfer (`200`) instead of creating duplicates, or `409` if reused with different parameters.
- **Simple Web UI + SQLite local mode**: `GET /` serves a lightweight dashboard (`app/static/index.html`) for creating, filtering, and cancelling transfers. When `DATABASE_URL`/`DB_HOST` are unset, the API automatically initializes and seeds a local SQLite database (`wiremit.db`).
- **Automated test coverage**: All endpoints, idempotency behavior, and the fee calculator are covered by `pytest` tests (`tests/test_fees.py` and `tests/test_api.py`).

## Project Structure

- `schema.sql` — PostgreSQL schema (`customers`, `recipients`, `transfers`) with constraints, indexes, and sample data (4 customers, 5 recipients, 12 transfers).
- `queries.sql` — Reporting queries for (a) stale `PENDING` transfers (> 1 hour), (b) monthly totals per customer, and (c) customers with no transfers.
- `app/fees.py` — Fixed `calculate_fee` (3% fee, minimum USD 2.00) and amount validation (USD 10.00–1,000.00).
- `app/db.py`, `app/schemas.py`, `app/main.py` — FastAPI service reading database settings from environment variables.
- `tests/` — Unit and API integration tests (`pytest`).
- `Dockerfile`, `docker-compose.yml`, `.env.example` — One-command containerized setup with PostgreSQL.
- `.github/workflows/ci.yml` — GitHub Actions CI running `pytest` on every push.

## Assumptions

- `amount` is validated in USD between `10.00` and `1000.00` inclusive, rounded to 2 decimal places.
- `GET /customers/{id}/transfers` returns `404` if the customer does not exist, and `400` if an invalid `?status=` filter is supplied.
- Query `(b)` in `queries.sql` aggregates all transfers created in the current calendar month (`DATE_TRUNC('month', NOW())`).
- When `DATABASE_URL` and `DB_HOST` are unset (such as in unit/CI tests), `app/db.py` falls back to a local SQLite database so tests run without an external database server.

## How to Start the Service

### Option 1: Docker Compose (Recommended — API + PostgreSQL + Sample Data)

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (automatically loads `schema.sql`) and the FastAPI service:
   ```bash
   docker compose up --build
   ```
3. The API will be available at `http://localhost:8000` (interactive docs at `http://localhost:8000/docs`).

To run the reporting queries against the Docker PostgreSQL container:
```bash
docker compose exec -T db psql -U wiremit -d wiremit -f - < queries.sql
```

### Option 2: Run Locally with Python

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

## How to Run the Tests

```bash
pytest -v
```

## What I Would Do Next

1. **Idempotency keys** on `POST /transfers` so retried client requests never create duplicate transfers.
2. **Database migrations** (e.g. Alembic) instead of raw `schema.sql` drops for safe production schema evolution.
3. **Authentication & authorization** (JWT/API keys) so customers can only view and cancel their own transfers.
4. **Background payout worker & webhooks** to transition `PENDING` transfers to `PAID` or `FAILED` asynchronously.
