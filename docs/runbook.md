# Operations Runbook

## Local Stack (`make up`)
1. `cp .env.example .env`
2. `make up` (starts `db` pgvector, `redis`, `api`, `worker`, `web`)
3. Run migrations & seed:
   ```bash
   docker compose exec api alembic upgrade head
   make seed
   ```

## Database Backup & Restore
- **Backup (PostgreSQL):**
  ```bash
  docker compose exec -T db pg_dump -U propagent propagent > backup_$(date +%Y%m%d).sql
  ```
- **Restore:**
  ```bash
  docker compose exec -T db psql -U propagent propagent < backup_YYYYMMDD.sql
  ```

## Running Tests & Evaluation
- Backend unit/E2E tests: `cd backend && pytest`
- Linting & typecheck: `make lint`
- Full evaluation report: `make eval` (writes `backend/eval/reports/eval_report.json` and `.md`)
