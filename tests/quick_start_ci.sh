#!/usr/bin/env bash
# Run only in a fresh checkout with free Compose container names and ports.
set -eu
export COMPOSE_PROJECT_NAME="inventory-ci-$$"
export DB_PASS SECRET_KEY
DB_PASS=$(venv/bin/python -c 'import secrets; print(secrets.token_hex(24))')
SECRET_KEY=$(venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')
compose() { docker compose --env-file .env.example "$@"; }
trap 'compose down -v' EXIT
compose up -d --wait db redis_server
compose build app
compose run --rm app alembic upgrade head
compose run --rm app alembic check
compose up -d app celery_worker
venv/bin/python -m tests.quick_start_smoke "http://127.0.0.1:${API_HOST_PORT:-8000}"
compose exec -T app python - <<'PY'
from app.tasks.worker import check_stock_routine, send_notification_email
assert send_notification_email.delay("smoke").get(timeout=45) == "Email Sent for smoke"
assert check_stock_routine.delay().get(timeout=15) == "Pengecekan rutin selesai."
PY
