# Ask Bhalo

Ask Bhalo is a commercial **data-product platform**.

It acquires public data from authoritative Canadian sources and publishes it as:

* clean
* standardized
* governed
* quality-controlled
* historically versioned
* semantically documented
* API-accessible

**data products**.

This is not a dashboard project, a scraper, or a generic data lake.

Increment 01 delivers the reusable lifecycle and the first product:

**Ontario Electricity Demand** (`energy.ontario.electricity_demand`)

sourced from the IESO Hourly Ontario and Market Demand report.

## Architecture

```text
Authoritative Public Source
        ↓
Source Registry
        ↓
Ingestion (source adapter)
        ↓
Immutable Raw Snapshot
        ↓
Source Validation
        ↓
Standardization
        ↓
Canonical Modelling
        ↓
Data Quality
        ↓
Metadata + Lineage
        ↓
Curated Data Product
        ↓
Derived Metrics
        ↓
API / Download / Product page
```

IESO is the first adapter. The adapter interface is publisher-agnostic so OEB, CER, NRCan, Statistics Canada, and others can be added later without rewriting the platform.

See `docs/architecture/system-overview.md` and `docs/architecture/data-flow.md`.

## Local setup

### Prerequisites

* Python 3.11+
* Node.js 20+
* Docker (for PostgreSQL)

### 1. Environment

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### 2. Database

```powershell
docker compose up -d
alembic upgrade head
python -m data_platform.cli seed
python -m data_platform.cli catalog ieso --file tests\fixtures\ieso_data_directory.html
```

The catalog command discovers every IESO Data Directory report. It does not ingest those files.

### 3. Ingest IESO demand

Historical backfill:

```powershell
python -m data_platform.cli ingest ieso-demand --year 2025
```

Current refresh (year-to-date `PUB_Demand.csv`):

```powershell
python -m data_platform.cli ingest ieso-demand --current
```

Local file (tests / offline):

```powershell
python -m data_platform.cli ingest ieso-demand --file tests\fixtures\ieso_demand_valid.csv
```

### 4. API

```powershell
uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000
```

Health: http://localhost:8000/health  
OpenAPI: http://localhost:8000/docs

Do not open the API origin in a browser as the product UI.

### 5. Web

```powershell
cd apps\web
copy ..\..\ .env.example .env.local 2>$null
npm install
$env:NEXT_PUBLIC_API_URL="http://localhost:8000"
npm run dev
```

## Canonical local runtime

Use **one** frontend origin and **one** API origin. Chrome and the IDE browser must match.

| Surface | Canonical URL |
|---|---|
| Frontend (Next.js) | http://localhost:3000 |
| API (FastAPI) | http://localhost:8000 |
| Commercial OpenAPI | http://localhost:8000/docs |
| Admin API explorer | http://localhost:3000/admin/docs |
| Runtime diagnostics | http://localhost:3000/admin/runtime |

`localhost` and `127.0.0.1` are different browser origins. Cookies and Admin sessions do not transfer between them. Prefer `http://localhost:3000`. CORS also allows `http://127.0.0.1:3000` so an accidental IP URL still reaches the API.

### Local Admin identity (DEV-ONLY)

This is not production authentication.

1. Set `ASK_BHALO_DEV_ROLE=ADMIN` in `apps/web/.env.local`.
2. Keep `ASKBHALO_ADMIN_API_KEY` equal to backend `DEV_API_KEY_ADMIN` (`askbhalo_dev_admin` locally).
3. Open http://localhost:3000/admin in Chrome and in the IDE browser.

Alternatively, sign in at `/account` with the local administrator API key. Customer keys never unlock Admin.

Admin → System / Runtime shows frontend build, API base URL, database **name**, and migration head. It never shows credentials.

### Separate process lifecycles

Start these in **separate** terminals. A capture CLI crash must not take down the customer or Admin UI.

| Process | Command | Port |
|---|---|---|
| API | `uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000` | 8000 |
| Frontend | `npm run dev` in `apps\\web` | 3000 |
| Capture / backfill | `python -m data_platform.cli ingest …` | none |

Do not wrap frontend, API, and ingest in one fail-fast process group.

### Databases

| Role | Database |
|---|---|
| Development / live UI | `askbhalo` |
| Automated tests only | `askbhalo_test` |

Never point the live API at `askbhalo_test`. Tests refuse to rebuild any database that is not `askbhalo_test`.

Open http://localhost:3000

## Tests

```powershell
pytest
```

Unit and data-quality tests do not require PostgreSQL. Integration tests use a dedicated `askbhalo_test` database. They never write to the developer `askbhalo` database. If `askbhalo_test` does not exist, pytest creates it (the `askbhalo` role must be allowed to create databases, as in the Compose image).

Do not re-ingest developer data after running tests.

## Project layout

```text
apps/api          FastAPI
apps/web          Next.js product shell
data_platform/    Ingestion, quality, lineage, orchestration
db/migrations     Alembic
docs/             Architecture, sources, product, ADRs
storage/          Immutable raw artifacts (local)
tests/            Unit, integration, data quality
```

## Licence note

IESO public reports remain IESO publications. Ask Bhalo preserves source artifacts and publishes a derived, documented product. Consumers should review IESO terms of use.
