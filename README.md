# PropAgent AI

PropAgent AI is a Pakistan real-estate research and sales-management platform. Estimates are ranges, asking prices remain asking prices, and investment results depend on stated assumptions. The interface does not claim legal verification or guaranteed returns.

## Architecture

- **API:** Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2 and Alembic (`backend/app.main:app`).
- **Web:** Next.js 16, React and Tailwind CSS (`web/`).
- **Data:** PostgreSQL 16 with pgvector; Redis supports background work.
- **Existing behavior:** The Flask/Jinja application remains available as the optional `legacy-web` Compose profile while API and UI behavior are migrated and checked. Its current health and characterization tests remain in place.
- **AI/data core:** Existing Python agent, ingestion, retrieval, OCR, reporting and ML modules are retained and extended behind typed contracts.

The v2.4.3 source package is preserved in `docs/spec_package_v2_4_3/`. See [the Phase 0 implementation plan](docs/implementation-plan-phase0-contracts.md) and [API contract notes](docs/API_CONTRACTS.md).

## Run the foundation preview

Install Docker Compose, then create a local environment file. The example contains placeholders only; generate unique values before starting the services.

```powershell
if (Test-Path .env) { throw 'Keep the existing .env and update its values manually.' }
Copy-Item .env.example .env
$secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$dbSecret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$envText = Get-Content .env -Raw
$envText = $envText.Replace('REPLACE_WITH_RANDOM_SECRET', $secret)
$envText = $envText.Replace('REPLACE_WITH_RANDOM_DATABASE_PASSWORD', $dbSecret)
[IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), $envText, [Text.UTF8Encoding]::new($false))
Remove-Variable secret, dbSecret, envText
docker compose up --build
```

Open `http://localhost:3000` for the foundation preview and `http://localhost:8000/docs` for the API health/readiness docs. The preview deliberately contains no sample listings or market metrics. The existing Flask application can be started separately with `docker compose --profile legacy up --build legacy-web`.

The Zameen CSV supplied to the workspace is preserved at `zameen-property-data.csv`. Importing it is a separate data-ingestion step; its source rights and source-registry record must be established before it is used as market data.

## Local checks

```powershell
Set-Location backend
.venv\Scripts\pytest.exe -q -p no:cacheprovider
.venv\Scripts\ruff.exe check app tests eval scripts\export_api_contracts.py scripts\verify_v243_postgres.py
.venv\Scripts\mypy.exe app eval scripts\export_api_contracts.py scripts\verify_v243_postgres.py
Set-Location ..\web
npm ci
npm run typecheck
npm run build
```

PostgreSQL-specific migration and concurrency verification runs in CI against PostgreSQL 16 with `backend/scripts/verify_v243_postgres.py`.

## Creating the first admin

No default admin account or password is seeded. Use the legacy Flask CLI only while that interface is enabled:

```powershell
docker compose --profile legacy up -d legacy-web
docker compose exec legacy-web flask --app wsgi:app create-superadmin --email <your-email>
```

## Product boundaries

- Valuation is an estimate with a range; a listing price is an asking price.
- ROI/yield figures are assumption-based and are never guaranteed.
- OCR supports document completeness and red-flag extraction; it does not prove authenticity.
- Anomaly scores mean “needs review,” not fraud.
- Example or empty-state data is labeled “Illustrative — not real market data.”
