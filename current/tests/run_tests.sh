#!/bin/sh
set -eu

# Config (can be overridden by compose env or docker run -e)
DB_HOSTS="${DB_HOST:-db} db energy-db localhost"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${POSTGRES_USER:-postgres}"
DB_NAME="${POSTGRES_DB:-postgres}"
RETRIES="${RETRIES:-40}"
SLEEP="${SLEEP:-2}"

if [ -n "${POSTGRES_PASSWORD:-}" ]; then
  export PGPASSWORD="${POSTGRES_PASSWORD}"
fi

echo "Test runner: waiting for DB (hosts: $DB_HOSTS) port ${DB_PORT}, user ${DB_USER}..."

i=0
db_ok=0

# helper: try psql/pg_isready if present
_try_pg_isready() {
  for h in $DB_HOSTS; do
    if command -v pg_isready >/dev/null 2>&1; then
      if pg_isready -h "$h" -p "$DB_PORT" -U "$DB_USER" >/dev/null 2>&1; then
        echo "  pg_isready OK on $h"
        return 0
      else
        echo "  pg_isready no response on $h"
      fi
    else
      return 2
    fi
  done
  return 1
}

# fallback: use python to attempt a psycopg2 connection
_try_python_connect() {
  python - <<PYCODE 2>/dev/null
import os, sys
import time
try:
    import psycopg2
except Exception as e:
    sys.exit(2)
hosts = os.environ.get("DB_HOSTS","db").split()
port = int(os.environ.get("DB_PORT","5432"))
user = os.environ.get("DB_USER","postgres")
db = os.environ.get("DB_NAME","postgres")
pw = os.environ.get("PGPASSWORD", os.environ.get("POSTGRES_PASSWORD",""))
ok = False
for h in hosts:
    try:
        conn = psycopg2.connect(host=h, port=port, user=user, password=pw, dbname=db, connect_timeout=3)
        conn.close()
        print("python-connect OK on", h)
        ok = True
        break
    except Exception as e:
        print("python-connect failed on", h, ":", e)
if not ok:
    sys.exit(1)
PYCODE
  return $?
}

export DB_HOSTS DB_PORT DB_USER DB_NAME

while [ "$i" -lt "$RETRIES" ] && [ "$db_ok" -eq 0 ]; do
  i=$((i+1))
  _try_pg_isready
  rc=$?
  if [ "$rc" -eq 0 ]; then
    db_ok=1
    break
  elif [ "$rc" -eq 2 ]; then
    # pg_isready missing — try python fallback
    echo "pg_isready not found; trying Python psycopg2 fallback..."
    _try_python_connect
    if [ $? -eq 0 ]; then
      db_ok=1
      break
    fi
  fi
  echo "  waiting for db... (attempt $i/$RETRIES)"
  sleep "$SLEEP"
done

if [ "$db_ok" -ne 1 ]; then
  echo "Database not ready after $((RETRIES * SLEEP))s"
  exit 2
fi

echo "DB ready (one of hosts responded)."

# Ensure project source importable (core, api live in current/src)
export PYTHONPATH="/app/current:/app/current/src:${PYTHONPATH:-}"

echo "PYTHONPATH set to: $PYTHONPATH"
echo "DATABASE_URL: ${DATABASE_URL}"

# --- Schema provisioning / fixtures
# Prefer Alembic if an alembic.ini exists; otherwise try sample loader script
if [ "${DATABASE_URL#sqlite}" != "$DATABASE_URL" ]; then
  # SQLite — no remote DB; skip migrations
  echo "Detected SQLite; skipping alembic/migrations."
else
  # Likely postgres (or other remote DB). Run migrations if alembic present.
  if [ -f /app/current/alembic.ini ] || [ -d /app/current/alembic ]; then
    echo "Running alembic migrations (alembic.ini found)..."
    # Make sure alembic uses the container DATABASE_URL if alembic.ini sets sql_url placeholder
    # Use the env var so alembic (if configured to read env var) picks it up.
    export DATABASE_URL
    (cd /app/current && alembic upgrade head) || {
      echo "Alembic failed; continuing to fallback loader if available."
    }
  else
    echo "No alembic directory/ini found. Checking for sample loader..."
  fi

  # fallback: if you have a data loader script, run it to create tables/seed sample data
  if [ -f /app/current/src/data/load_sample_meter_data.py ]; then
    echo "Running sample loader to ensure tables exist (load_sample_meter_data.py)..."
    # loader may need DB URL in a slightly different format; provide both common forms
    python /app/current/src/data/load_sample_meter_data.py --db-url "${DATABASE_URL}" || true
  fi
fi

# Optionally run test-specific SQL in docker/db/initdb (when running against docker DB),
# only if files exist.
if [ -d /app/docker/db/initdb ]; then
  for f in /app/docker/db/initdb/*.sql; do
    if [ -f "$f" ]; then
      echo "Applying initdb SQL: $f"
      psql -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -f "$f" || true    
    fi
  done
fi

# Run pytest in repo root (current)
cd /app/current
# Run pytest; allow passing additional args through the environment variable PYTEST_ARGS
PYTEST_ARGS="${PYTEST_ARGS:-}"
echo "Running pytest..."
pytest -q tests/ ${PYTEST_ARGS} || rc=$?
# If pytest set rc unset then rc=0
rc=${rc:-0}
echo "pytest exit code: $rc"
exit $rc
