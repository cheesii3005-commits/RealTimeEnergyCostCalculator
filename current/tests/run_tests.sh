#!/bin/sh
set -eu

# Config (can be overridden by compose env)
DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${POSTGRES_USER:-postgres}"
RETRIES="${RETRIES:-60}"
SLEEP="${SLEEP:-1}"

echo "Test runner: waiting for DB ${DB_HOST}:${DB_PORT} (pg_isready)..."

i=0
until pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" >/dev/null 2>&1 || [ "$i" -ge "$RETRIES" ]; do
  i=$((i+1))
  echo "  waiting for db... ($i/$RETRIES)"
  sleep "$SLEEP"
done

if ! pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" >/dev/null 2>&1; then
  echo "Database not ready after $((RETRIES * SLEEP))s"
  exit 2
fi

echo "DB ready. Running pytest..."

# Make current/src importable (core, api live in current/src)
export PYTHONPATH="/app/current/src:${PYTHONPATH:-}"

# show debug info (optional)
echo "PYTHONPATH set to: $PYTHONPATH"
python - <<'PY'
import sys, os
print("python executable:", sys.executable)
print("sys.path preview:")
for p in sys.path[:10]:
    print("  ", p)
print("cwd:", os.getcwd())
PY

# run pytest, collect & run
# -vv shows collection and test output
# -q is quiet; choose one. We'll use -vv for maximum visibility
pytest -vv current/tests || rc=$?

# capture exit code and print
rc=${rc:-$?}
echo "pytest exit code: $rc"

# exit with pytest return code so docker/CI reflect test result
exit $rc
