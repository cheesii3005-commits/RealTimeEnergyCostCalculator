## Energy Cost Calculator API

### Overview
- FastAPI service to validate tariffs, upload tariffs, calculate bills, and fetch latest bills.
- Uses existing DB schema. Results are stored in `calc_runs.result_summary_json`.

### Run the API
```bash
export DATABASE_URL=postgresql+psycopg2://USER:PASS@HOST:PORT/DB
cd current/src/api
uvicorn main:app --reload
# Swagger UI: http://localhost:8000/docs
```

### Endpoints

#### POST `/validate`
Validate a tariff JSON against schema + extra semantic checks.
- Returns `{ valid: true }` or `{ valid: false, errors: [...] }`.

Example:
```bash
curl -sS -X POST http://localhost:8000/validate \
  -H 'Content-Type: application/json' \
  -d @current/tariffs/shell-2024-04-01.json | jq
```

#### POST `/upload-tariff`
Validate then persist a tariff as a `TariffVersion`.
- Body: tariff JSON (matching `docker/tariff_schema.json`).
- Response: `{ success, tariff_version_id, message }`.

Example:
```bash
curl -sS -X POST http://localhost:8000/upload-tariff \
  -H 'Content-Type: application/json' \
  -d @current/tariffs/shell-2024-04-01.json | jq
```

#### POST `/calculate`
Compute a bill for a customer and store the result (idempotent via checksum unless `force=true`).
- Body JSON:
  - `customer_id` (int)
  - `tariff_version_id` (int)
  - `start` (ISO datetime)
  - `end` (ISO datetime)
  - `force` (bool, optional)
- Response: `{ calc_run_id, total_cost, breakdown, units, ... }`

Example:
```bash
curl -sS -X POST http://localhost:8000/calculate \
  -H 'Content-Type: application/json' \
  -d '{
    "customer_id": 1,
    "tariff_version_id": 10,
    "start": "2023-08-01T00:00:00",
    "end":   "2023-08-31T23:59:59",
    "force": false
  }' | jq
```

#### GET `/customers/{customer_id}/bills?tariff_version_id=...`
Fetch the most recent stored bill for the customer/tariff.
- Query: `tariff_version_id` (required)
- Response: `{ calc_run_id, customer_id, tariff_version_id, calculated_at, ...result }`

Example:
```bash
curl -sS "http://localhost:8000/customers/1/bills?tariff_version_id=10" | jq
```

### Calculation (high-level)
- Reads meter data for `[start, end)` and aggregates usage: `total`, `peak`, `off_peak`, `shoulder`.
- Applies tariff components with tiered `rate_schedule` and `unit` conversion:
  - Supports units like `c/kWh`, `c/day`, `$/kVA/Mth`, `$/meter/year` (cents → dollars; month/year prorated by days).
- Safe expression evaluation per component using variables:
  - `total_usage`, `peak_usage`, `off_peak_usage`, `shoulder_usage`, `max_kva`, `incentive_kva`, `rate`, `loss_factor`, `days`.
- Produces `{ total_cost, breakdown{ component_id: { units_used, unit_label, cost, debug } }, units: 'AUD' }`.

### Notes
- CORS allows `http://localhost:3000` by default.
- Tariff validation uses `docker/tariff_schema.json` (fallback `current/docs/tariff_schema.json`).
- `force=true` on `/calculate` creates a new calc run even if checksum matches.

