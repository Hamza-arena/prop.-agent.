.PHONY: up down seed test eval lint logs

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

seed:
	docker compose exec api python -m app.data_pipeline.seed

test:
	cd backend && pytest
	cd web && npm test -- --if-present

eval:
	cd backend && python -m eval.run_eval

lint:
	cd backend && ruff check app tests && mypy app
	cd web && npm run lint
