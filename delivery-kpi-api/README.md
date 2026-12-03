# Delivery KPI API

[![ci](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuel-Isaiah/Software_Dev/actions/workflows/ci.yml)

A REST API for tracking shipments and reporting **on-time delivery performance by carrier**, built with
FastAPI, SQLAlchemy 2 and Pydantic v2.

It turns the delivery-KPI reporting I used to build as dashboards into a service other systems can call:
shipments go in (one at a time or as a CSV batch), and KPIs come out as JSON.

## Features

- CRUD-style endpoints for shipments with validation (dates must be in order, references unique)
- **CSV bulk load** that inserts the good rows and returns the bad ones by file line number
- Filtering and pagination on `GET /shipments`
- `GET /kpis`: on-time rate, average transit days and open-and-late count, overall and per carrier
- KPI logic in plain functions (`app/kpis.py`), unit-tested separately from HTTP
- Interactive OpenAPI docs at `/docs`
- Tests use an isolated in-memory database per test; CI on GitHub Actions; Dockerfile included

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m scripts.seed --count 500        # optional sample data
uvicorn app.main:app --reload
# open http://127.0.0.1:8000/docs
```

With Docker:

```bash
docker build -t delivery-kpi-api .
docker run -p 8000:8000 -v kpi-data:/data delivery-kpi-api
```

Set `DATABASE_URL` to use Postgres or another SQLAlchemy-supported database (add the driver to requirements).

## Endpoints

| Method | Path | What it does |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/shipments` | Create one shipment (409 on duplicate reference) |
| `POST` | `/shipments/bulk` | Upload a CSV; returns `{inserted, errors: [{line, error}]}` |
| `GET` | `/shipments` | Filter by `carrier`, `shipped_from`, `shipped_to`, `delivered`; paginate with `limit`/`offset` |
| `GET` | `/shipments/{id}` | One shipment with computed `status` |
| `PATCH` | `/shipments/{id}/deliver` | Record the delivery date |
| `GET` | `/kpis` | KPI report; optional `shipped_from`, `shipped_to`, `as_of` |

Example:

```bash
curl -s localhost:8000/kpis | jq '.by_carrier[0]'   # after seeding 500 sample shipments
```

```json
{
  "carrier": "Canada Post",
  "shipments": 88,
  "delivered": 80,
  "on_time_rate": 0.875,
  "avg_transit_days": 3.74,
  "late_open": 5
}
```

## KPI definitions

- **On-time rate** = delivered on or before `promised_on` / delivered shipments. Open shipments are excluded so the
  rate is not dragged down by parcels still in transit.
- **Average transit days** = mean of `delivered_on - shipped_on` over delivered shipments.
- **Late open** = not delivered and `as_of` is past `promised_on`. This catches problems before they show up in the
  on-time rate.

`as_of` exists so reports are reproducible (and testable) for any date.

## Tests

```bash
pytest -q
```

## Next steps I'd like to add

- Auth (API keys) and rate limiting
- Alembic migrations
- Weekly trend endpoint (`/kpis/trend?bucket=week`)

MIT licensed.
