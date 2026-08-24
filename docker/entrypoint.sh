#!/usr/bin/env bash
set -euo pipefail

wait_for_postgres() {
  python - <<'PY'
import asyncio
import os
import sys

import asyncpg


async def main() -> None:
    dsn = (
        f"postgresql://{os.environ.get('POSTGRES_USER', 'rag')}:"
        f"{os.environ.get('POSTGRES_PASSWORD', 'rag')}@"
        f"{os.environ.get('POSTGRES_HOST', 'postgres')}:"
        f"{os.environ.get('POSTGRES_PORT', '5432')}/"
        f"{os.environ.get('POSTGRES_DB', 'rag')}"
    )
    for attempt in range(60):
        try:
            connection = await asyncpg.connect(dsn)
            await connection.close()
            return
        except Exception:
            await asyncio.sleep(1)
    sys.exit("postgres is not reachable")


asyncio.run(main())
PY
}

case "${1:-api}" in
  api)
    wait_for_postgres
    alembic upgrade head
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${UVICORN_WORKERS:-1}"
    ;;
  worker)
    wait_for_postgres
    exec arq app.worker.main.WorkerSettings
    ;;
  migrate)
    wait_for_postgres
    exec alembic upgrade head
    ;;
  *)
    exec "$@"
    ;;
esac
