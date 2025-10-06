
import os
import json
import sys
import logging
from datetime import datetime, timedelta
import psycopg2
from psycopg2.extras import Json, DictCursor

# ---- Configuration ----
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/energy")
TARIFF_JSON_PATH = os.getenv("TARIFF_JSON", "tariff_schema.json")
SAMPLE_METER_N = int(os.getenv("SAMPLE_METER_N", "24"))  # number of hourly readings (default: 24)
SAMPLE_METER_INTERVAL_MINUTES = int(os.getenv("SAMPLE_METER_INTERVAL_MINUTES", "60"))

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# ---- Helper functions ----

def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)


def find_region(cur, name):
    cur.execute("SELECT id FROM region WHERE name = %s", (name,))
    row = cur.fetchone()
    return row["id"] if row else None

def create_region(cur, name, loss_factor=1.0):
    cur.execute("INSERT INTO region (name, loss_factor) VALUES (%s, %s) RETURNING id", (name, loss_factor))
    return cur.fetchone()["id"]

def find_customer(cur, name, region_id):
    cur.execute("SELECT id FROM customer WHERE name = %s AND region_id = %s", (name, region_id))
    row = cur.fetchone()
    return row["id"] if row else None

def create_customer(cur, name, address, region_id):
    cur.execute("INSERT INTO customer (name, address, region_id) VALUES (%s, %s, %s) RETURNING id",
                (name, address, region_id))
    return cur.fetchone()["id"]

def find_tariff_plan(cur, name, region_id):
    cur.execute("SELECT id FROM tariff_plan WHERE name = %s AND region_id = %s", (name, region_id))
    row = cur.fetchone()
    return row["id"] if row else None

def create_tariff_plan(cur, name, region_id, description=None):
    cur.execute("INSERT INTO tariff_plan (name, region_id, description) VALUES (%s, %s, %s) RETURNING id",
                (name, region_id, description))
    return cur.fetchone()["id"]

def find_tariff_version(cur, plan_id, version_value=None, tariff_code=None):
    # Prefer matching by (tariff_plan_id, version) if version provided
    if version_value is not None:
        cur.execute("SELECT id FROM tariff_versions WHERE tariff_plan_id = %s AND version = %s", (plan_id, version_value))
        row = cur.fetchone()
        if row:
            return row["id"]
    # fallback: try to find by tariff_code inside JSON
    if tariff_code:
        cur.execute("SELECT id FROM tariff_versions WHERE tariff_plan_id = %s AND canonical_json->>'tariff_code' = %s",
                    (plan_id, tariff_code))
        row = cur.fetchone()
        if row:
            return row["id"]
    return None

def create_tariff_version(cur, plan_id, canonical_json, version, uploaded_by, effective_from, effective_to=None):
    cur.execute(
        """
        INSERT INTO tariff_versions
            (tariff_plan_id, canonical_json, version, uploaded_by, effective_from, effective_to)
        VALUES (%s, %s::jsonb, %s, %s, %s, %s)
        RETURNING id
        """,
        (plan_id, json.dumps(canonical_json), version, uploaded_by, effective_from, effective_to)
    )
    return cur.fetchone()["id"]

def meter_readings_exist(cur, customer_id):
    cur.execute("SELECT 1 FROM meter_reading WHERE customer_id = %s LIMIT 1", (customer_id,))
    return cur.fetchone() is not None

def insert_sample_meter_readings(cur, customer_id, n=SAMPLE_METER_N, interval_min=SAMPLE_METER_INTERVAL_MINUTES):
    logging.info("Seeding %d sample meter readings (interval %d min) for customer_id=%s", n, interval_min, customer_id)
    now = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(minutes=interval_min * n)
    for i in range(n):
        ts = start + timedelta(minutes=interval_min * i)
        # simple synthetic pattern: base + sin wave-ish
        val = round(0.5 + (i % 24) * 0.1, 4)  # simple increasing pattern for demo
        cur.execute("INSERT INTO meter_reading (customer_id, timestamp, kwh_used) VALUES (%s, %s, %s)",
                    (customer_id, ts, val))


def create_demo_calc_run(cur, tariff_version_id, customer_id, result_summary=None, status="completed"):
    # Check if an existing calc_run for same tariff_version + customer exists (simple dedupe)
    cur.execute("SELECT id FROM calc_runs WHERE tariff_version_id = %s AND customer_id = %s LIMIT 1",
                (tariff_version_id, customer_id))
    row = cur.fetchone()
    if row:
        logging.info("Found existing calc_run id=%s for tariff_version=%s customer=%s", row["id"], tariff_version_id, customer_id)
        return row["id"]
    # Insert new run
    cur.execute(
        "INSERT INTO calc_runs (tariff_version_id, customer_id, started_at, finished_at, status, result_summary_json) "
        "VALUES (%s, NOW(), NOW(), NOW(), %s, %s::jsonb) RETURNING id",
        (tariff_version_id, customer_id, status, Json(result_summary or {}))
    )
    return cur.fetchone()["id"]


# ---- Main ----
def main():
    if not os.path.exists(TARIFF_JSON_PATH):
        logging.error("Tariff JSON not found at %s", TARIFF_JSON_PATH)
        sys.exit(2)

    with open(TARIFF_JSON_PATH, "r", encoding="utf-8") as fh:
        tariff_json = json.load(fh)

    # try to extract helpful metadata from tariff_json
    tariff_code = tariff_json.get("tariff_code") or tariff_json.get("code") or None
    tariff_version_value = None
    # tariff_json may have "version" as string or int
    if "version" in tariff_json:
        try:
            tariff_version_value = int(tariff_json["version"])
        except Exception:
            tariff_version_value = None

    # demo constants (could be env vars)
    region_name = "Victoria"
    region_loss_factor = float(tariff_json.get("loss_factor", 1.0))
    customer_name = "Demo Customer"
    customer_address = "123 Demo St, VIC"
    plan_name = tariff_json.get("provider", "Shell Energy") + " - Demo Plan"
    plan_description = tariff_json.get("description", "Imported from tariff_schema.json")
    uploaded_by = os.getenv("USER") or "seed.py"
    effect_from_str = tariff_json.get("effective_from") or datetime.utcnow().date().isoformat()

    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                # REGION
                region_id = find_region(cur, region_name)
                if not region_id:
                    logging.info("Creating region %s", region_name)
                    region_id = create_region(cur, region_name, region_loss_factor)
                else:
                    logging.info("Region exists id=%s", region_id)

                # CUSTOMER
                customer_id = find_customer(cur, customer_name, region_id)
                if not customer_id:
                    logging.info("Creating customer %s", customer_name)
                    customer_id = create_customer(cur, customer_name, customer_address, region_id)
                else:
                    logging.info("Customer exists id=%s", customer_id)

                # TARIFF PLAN
                plan_id = find_tariff_plan(cur, plan_name, region_id)
                if not plan_id:
                    logging.info("Creating tariff plan %s", plan_name)
                    plan_id = create_tariff_plan(cur, plan_name, region_id, plan_description)
                else:
                    logging.info("Tariff plan exists id=%s", plan_id)

                # TARIFF VERSION
                existing_tv_id = find_tariff_version(cur, plan_id, version_value=tariff_version_value, tariff_code=tariff_code)
                if existing_tv_id:
                    logging.info("Tariff version already exists id=%s (plan=%s version=%s code=%s)",
                                 existing_tv_id, plan_id, tariff_version_value, tariff_code)
                    tariff_version_id = existing_tv_id
                else:
                    eff_from = effect_from_str
                    eff_to = tariff_json.get("effective_to")
                    logging.info("Creating tariff version (plan=%s, version=%s, code=%s)", plan_id, tariff_version_value, tariff_code)
                    tariff_version_id = create_tariff_version(cur, plan_id, tariff_json,
                                                              tariff_version_value or 1, uploaded_by, eff_from, eff_to)
                    logging.info("Created tariff_version id=%s", tariff_version_id)

                # METER READINGS (if none exist)
                if not meter_readings_exist(cur, customer_id):
                    insert_sample_meter_readings(cur, customer_id, n=SAMPLE_METER_N, interval_min=SAMPLE_METER_INTERVAL_MINUTES)
                    logging.info("Inserted sample meter readings for customer_id=%s", customer_id)
                else:
                    logging.info("Meter readings already exist for customer_id=%s; skipping insertion", customer_id)

                # DEMO CALC RUN
                result_summary = {
                    "note": "Demo result inserted by seed script",
                    "total_cost": 42.75,
                    "breakdown": {"supply": 10.0, "peak_usage": 25.0, "off_peak": 7.75},
                    "unit": "AUD",
                    "time_window": "last 24 hours"
                }
                calc_run_id = create_demo_calc_run(cur, tariff_version_id, customer_id, result_summary=result_summary, status="completed")
                logging.info("Calc run ready id=%s", calc_run_id)

        # committed
        logging.info("Seeding completed successfully.")
        print(json.dumps({
            "region_id": region_id,
            "customer_id": customer_id,
            "tariff_plan_id": plan_id,
            "tariff_version_id": tariff_version_id,
            "calc_run_id": calc_run_id
        }, indent=2))
    except Exception as e:
        logging.exception("Seeding failed: %s", e)
        sys.exit(3)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
