from fastapi import FastAPI, Depends, HTTPException, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime, date, timedelta
from decimal import Decimal
from starlette.requests import Request
from fastapi import UploadFile, File, Form
import io
import csv
from dateutil import parser as _dt_parser
from copy import deepcopy
import time
from datetime import timezone
import subprocess
import shlex
from pathlib import Path
import signal

from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import NoResultFound, IntegrityError
import sys, os
import json
import logging

from typing import Dict, Any, List
from jsonschema import Draft7Validator
sys.path.append(os.path.abspath(os.path.join(__file__, "..", "..")))

from core.models import Customer, MeterReading
from core.database import get_db
from core.services.calc import calculate_bill, upsert_calc_run
from core.services.checksum import compute_checksum
from core.models import CalcRun, TariffVersion, TariffPlan, Invoice
from core.safe_eval import DEFAULT_FUNCTIONS, ALLOWED_VAR_NAMES

import ast
from zoneinfo import ZoneInfo
LOCAL_TZ_NAME = os.environ.get("TARIFF_LOCAL_TZ", "Australia/Melbourne")
LOCAL_TZ = ZoneInfo(LOCAL_TZ_NAME)

FORBIDDEN_NODE_TYPES = (
    ast.Attribute, ast.Subscript, ast.Lambda, ast.ListComp, ast.SetComp,
    ast.DictComp, ast.GeneratorExp, ast.Import, ast.ImportFrom, ast.Global,
    ast.Nonlocal
)

ALLOWED_CALL_FUNC = (ast.Name,)  # only simple function names, no attribute calls

# minimal safe AST validation function
# used instead of core.safe_eval for quick validation 
def validate_calculation_ast(expr: str) -> Optional[str]:
    """
    Return None if ok, else error message string.
    This parses expression in mode='eval' and rejects:
      - explicitly forbidden AST node types,
      - function calls where func is not a plain name (avoid math.sin as attribute),
      - names with leading '__' (dunder).
    """
    if not isinstance(expr, str):
        return "calculation must be a string"
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        return f"syntax error: {e.msg}"
    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_NODE_TYPES):
            return f"forbidden construct in calculation: {node.__class__.__name__}"
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                return "only simple function calls allowed (no attribute calls)"
            if node.func.id.startswith("__"):
                return "dunder function calls forbidden"
            # check function name is in whitelist
            if node.func.id not in DEFAULT_FUNCTIONS:
                return f"function '{node.func.id}' not allowed"
        if isinstance(node, ast.Name):
            if node.id.startswith("__"):
                return "dunder names forbidden"
            # allow function names (they appear as Name nodes), but also allow allowed var names and usage_* patterns
            if node.id in DEFAULT_FUNCTIONS:
                continue
            if node.id in ALLOWED_VAR_NAMES:
                continue
            if node.id.startswith("usage_") or node.id.startswith("network_"):
                continue
            # allow numeric literals handled elsewhere; but a bare unknown name is forbidden
            return f"unknown name in calculation: {node.id}"
    return None

# Set up logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('api_debug.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


app = FastAPI(title="Calculator API")

# Add CORS middleware
app.add_middleware(
  CORSMiddleware,
  allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)

class CalcStoreRequest(BaseModel):
    customer_id: int
    tariff_version_id: int
    start: datetime
    end: datetime
    force: Optional[bool] = False
    plan_name: Optional[str] = None   
    demo_live: Optional[bool] = False


# Add OPTIONS handlers for CORS preflight
@app.options("/validate")
async def validate_options():
    return {"message": "OK"}

@app.options("/calculate")
async def calculate_options():
    return {"message": "OK"}

@app.options("/upload-tariff")
async def upload_tariff_options():
    return {"message": "OK"}

@app.options("/upload-meter")
async def upload_meter_options():
    return {"message": "OK"}

@app.post("/upload-meter")
async def upload_meter(file: UploadFile = File(...), customer_id: int | None = Form(None), db: Session = Depends(get_db)):
    """
    Accepts a CSV file and writes meter readings into meter_reading table.
    CSV must contain a timestamp-like column and a kWh/usage column.
    Optional form field: customer_id (int). If omitted a new Customer will be created.
    """
    # Read file bytes -> text
    contents = await file.read()
    try:
        text_io = io.StringIO(contents.decode('utf-8'))
    except Exception:
        text_io = io.StringIO(contents.decode('latin1', errors='ignore'))

    reader = csv.DictReader(text_io)
    # Ensure we have fieldnames
    orig_fieldnames = reader.fieldnames or []
    if not orig_fieldnames:
        raise HTTPException(status_code=400, detail="CSV file has no header row or could not be read")

    # Build mapping lowercase -> original so we can search case-insensitively
    header_lc_to_orig = {h.lower(): h for h in orig_fieldnames}

    # Lowercased header list for heuristic checks
    headers_lc = list(header_lc_to_orig.keys())

    # heuristic column selection (case-insensitive)
    ts_candidates_lc = [h for h in headers_lc if any(tok in h for tok in ("timestamp", "time", "date", "reading"))]
    usage_candidates_lc = [h for h in headers_lc if any(tok in h for tok in ("kwh", "usage", "consumption", "kw", "energy"))]

    if not ts_candidates_lc or not usage_candidates_lc:
        # helpful error telling user what headers were found
        raise HTTPException(status_code=400,
            detail=f"Couldn't detect timestamp or usage columns. Found headers: {orig_fieldnames}")

    # Use the ORIGINAL header strings (not lowercased) for DictReader row access
    ts_col = header_lc_to_orig[ts_candidates_lc[0]]
    usage_col = header_lc_to_orig[usage_candidates_lc[0]]

    # determine customer
    if customer_id:
        customer = db.get(Customer, customer_id)
        if not customer:
            raise HTTPException(status_code=404, detail=f"Customer id {customer_id} not found")
    else:
        # create a new short-lived customer record
        customer = Customer(name=f"uploaded-{int(time.time())}")
        db.add(customer)
        db.commit()
        db.refresh(customer)

    # parse and build rows
    rows = []
    inserted = 0
    for row in reader:
        raw_ts = row.get(ts_col)
        raw_usage = row.get(usage_col)
        if not raw_ts or raw_usage is None:
            continue
        # parse timestamp
        try:
            ts = _dt_parser.parse(raw_ts)
        except Exception:
            try:
                ts = datetime.fromisoformat(raw_ts)
            except Exception:
                continue

        # Normalize to tariff local naive
        if ts.tzinfo is not None:
            ts_local_naive = ts.astimezone(LOCAL_TZ).replace(tzinfo=None)
        else:
            ts_local_naive = ts

        # parse kwh
        try:
            kwh = Decimal(str(raw_usage).strip())
        except Exception:
            try:
                kwh = Decimal(str(float(raw_usage)))
            except Exception:
                continue

        mr = MeterReading(customer_id=customer.id, timestamp=ts_local_naive, kwh_used=kwh)

        rows.append(mr)

    if rows:
        db.add_all(rows)
        db.commit()
        inserted = len(rows)

    return {"customer_id": customer.id, "inserted": inserted, "file_filename": file.filename}

class SingleMeterReadingIn(BaseModel):
    customer_id: int
    timestamp: str  # ISO or human parseable — we'll parse to datetime
    kwh: float
    kva: float | None = None

@app.post("/ingest/meter-reading")
def ingest_meter_reading(payload: SingleMeterReadingIn, db: Session = Depends(get_db)):
    """
    Ingest a single meter row (JSON). Upserts by (customer_id + timestamp) to
    avoid duplicate rows when demo producer retries.
    """
    try:
        ts = _dt_parser.parse(payload.timestamp)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid timestamp: {payload.timestamp}")

    # Normalize to tariff local wall-time naive (so DB timestamp WITHOUT TIME ZONE stores local wall-time)
    if ts.tzinfo is not None:
        # convert aware -> tariff local -> drop tzinfo
        ts = ts.astimezone(LOCAL_TZ).replace(tzinfo=None)
    else:
        # assume incoming naive is already tariff local wall time; keep as-is
        ts = ts
    # Check for existing reading (unique by customer_id + timestamp)
    try:
        existing = db.execute(
            select(MeterReading).where(
                MeterReading.customer_id == payload.customer_id,
                MeterReading.timestamp == ts
            )
        ).scalars().first()
    except Exception:
        existing = None

    if existing:
        # Update if values differ (idempotent)
        changed = False
        if float(existing.kwh_used) != float(payload.kwh):
            existing.kwh_used = payload.kwh
            changed = True
        if payload.kva is not None and (existing.kva_demand is None or float(existing.kva_demand) != float(payload.kva)):
            existing.kva_demand = payload.kva
            changed = True
        if changed:
            try:
                db.add(existing)
                db.commit()
            except Exception as e:
                db.rollback()
                raise HTTPException(status_code=500, detail="DB write error while updating reading.")
        return {"status": "updated", "timestamp": ts.isoformat()}
    else:
        # Insert new reading
        try:
            mr = MeterReading(customer_id=payload.customer_id, timestamp=ts, kwh_used=payload.kwh, kva_demand=payload.kva)
            db.add(mr)
            db.commit()
            db.refresh(mr)
            return {"status": "inserted", "id": mr.id, "timestamp": ts.isoformat()}
        except IntegrityError:
            db.rollback()
            # race condition — try to return existing
            return {"status": "exists", "timestamp": ts.isoformat()}
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=500, detail=f"DB insert error: {e}")

def merge_variant_into_tariff(canonical: Dict[str, Any], variant_key: str) -> Dict[str, Any]:
    """
    Return a *new* tariff JSON (deepcopy) that has the variant overrides applied.
    This supports:
      - overrides.components: list of small component overrides (identified by id) -> find in canonical['components']
      - variant may include time_bands overrides
    Strategy:
      - deep copy canonical
      - find variant metadata at canonical['meta']['variants'][variant_key]
      - for each override component, find matching id in canonical['components'] and update fields,
        or append the override if not found.
      - override time_bands/time_zone if present.
    This is intentionally conservative: it only replaces fields present in the override entry.
    """
    merged = deepcopy(canonical or {})
    if not merged:
        return merged
    meta = merged.get("meta", {}) or {}
    variants = meta.get("variants", {}) or {}
    variant = variants.get(variant_key)
    if not variant:
        return merged

    overrides = variant.get("overrides", {}) or {}
    comp_overrides = overrides.get("components", []) or []

    # Ensure canonical components list exists
    components = merged.get("components", []) or []
    components_by_id = {c.get("id"): c for c in components if isinstance(c, dict) and c.get("id")}

    # Apply/merge component overrides
    for o in comp_overrides:
        if not isinstance(o, dict):
            continue
        cid = o.get("id")
        if not cid:
            continue
        base = components_by_id.get(cid)
        if base:
            # merge fields present in the override into the base component
            for k, v in o.items():
                # skip id (unchanged)
                if k == "id":
                    continue
                # if nested dict/list, replace — this mirrors variant intent (overrides)
                base[k] = deepcopy(v)
            components_by_id[cid] = base
        else:
            # add new component override if not present
            components.append(deepcopy(o))
            components_by_id[cid] = o

    # Rebuild components list preserving original ordering but applying updates
    merged_components = []
    known_ids = set()
    for c in components:
        cid = c.get("id")
        if cid and cid in components_by_id:
            merged_components.append(components_by_id[cid])
            known_ids.add(cid)
        else:
            merged_components.append(c)
    # add any components_by_id not already present
    for cid, comp in components_by_id.items():
        if cid not in known_ids:
            merged_components.append(comp)

    merged["components"] = merged_components

    # Merge time_bands if present in variant (replace full bands if provided)
    if "time_bands" in variant:
        merged["time_bands"] = deepcopy(variant.get("time_bands", []))

    # Merge any top-level metadata fields that the variant wants to override (non-destructive)
    for topk in ("time_zones", "time_zone", "time_zones", "meta"):
        if topk in variant:
            merged[topk] = deepcopy(variant[topk])

    return merged


@app.post("/calculate")
def calculate_and_store(req: CalcStoreRequest, db: Session = Depends(get_db)):
    tariff_override = None
    if getattr(req, "plan_name", None):
        tv_row = db.get(TariffVersion, req.tariff_version_id)
        if not tv_row:
            raise HTTPException(status_code=404, detail=f"Tariff version {req.tariff_version_id} not found")
        canonical = tv_row.canonical_json or {}
        merged = merge_variant_into_tariff(canonical, req.plan_name)
        logger.info(f"API: Using merged tariff for plan {req.plan_name} (tariff_version {req.tariff_version_id})")
        tariff_override = merged


    demo_enabled = bool(os.environ.get("DEMO_CLAMP_TO_LATEST")) or getattr(req, "demo", False)

    latest_ingested_ts = None
    effective_end = req.end  # default

    if demo_enabled and req.customer_id is not None:
        try:
            # Query latest timestamp for this customer from meter_reading table
            q = text("""
                SELECT MAX(timestamp) AS latest_ts
                FROM meter_reading
                WHERE customer_id = :cid
            """)
            row = db.execute(q, {"cid": int(req.customer_id)}).first()
            latest_ts_val = row[0] if row is not None else None
            if latest_ts_val is not None:
                # latest_ts_val is a datetime (naive or tz-aware depending on DB)
                latest_ingested_ts = latest_ts_val
                # ensure we compare same types: convert req.end (which may be str/datetime) to datetime
                try:
                    req_end_dt = req.end if isinstance(req.end, datetime) else datetime.fromisoformat(str(req.end))
                except Exception:
                    # fallback: leave effective_end unchanged
                    req_end_dt = None

                if req_end_dt is not None:
                    # If latest_ingested_ts is naive and req_end_dt has tzinfo, you may want to normalize.
                    # We will convert both to timestamps (UTC) for safe comparison:
                    def to_utc_ts(dt):
                        if dt.tzinfo is None:
                            # assume local naive is server local; treat as UTC for safe compare (or adjust as you want)
                            return dt.replace(tzinfo=timezone.utc).timestamp()
                        return dt.astimezone(timezone.utc).timestamp()

                    latest_ts_utc = to_utc_ts(latest_ingested_ts)
                    req_end_utc = to_utc_ts(req_end_dt)

                    if latest_ts_utc < req_end_utc:
                        # clamp
                        effective_end = latest_ingested_ts
                        logger.info("DEMO: Clamping requested end %s to latest ingested %s for customer %s",
                                    req.end, latest_ingested_ts, req.customer_id)
                    else:
                        effective_end = req.end
                else:
                    effective_end = req.end
        except Exception as e:
            logger.exception("DEMO: Failed to determine latest ingested timestamp: %s", e)
            latest_ingested_ts = None
            effective_end = req.end

    # If a tariff override is present we pass tariff_override as before
    # Pass effective_end into calculate_bill rather than req.end
    calc_start = req.start
    calc_end = effective_end

    # Call your existing calculate function (adapt signature if needed)
    result = calculate_bill(db, req.customer_id, req.tariff_version_id, calc_start, calc_end, tariff_override=tariff_override)

    # Add demo metadata to result for UI
    if latest_ingested_ts is not None:
        try:
            result["_demo_latest_ingested_ts"] = latest_ingested_ts.isoformat()
        except Exception:
            result["_demo_latest_ingested_ts"] = str(latest_ingested_ts)
    if effective_end is not None:
        try:
            result["_demo_effective_end"] = (effective_end.isoformat() if hasattr(effective_end, "isoformat") else str(effective_end))
        except Exception:
            result["_demo_effective_end"] = str(effective_end)
    # Pass tariff_override into calculate_bill — update calculate_bill signature to accept this optional override.
    # If calculate_bill doesn't yet accept an override you'll need to add it as described below.
    result = calculate_bill(db, req.customer_id, req.tariff_version_id, req.start, req.end, tariff_override=tariff_override)
    logger.info(f"API: Calculation result - total_cost: {result.get('total_cost', 'N/A')}")
    # --- compute deterministic checksum string (calls your checksum helper) ---
    try:
        checksum_value = compute_checksum(db, req.customer_id, req.tariff_version_id, req.start, req.end)
        logger.info("API: Computed checksum: %s", checksum_value)
    except Exception as e:
        # defensive: log but continue with a fallback checksum (str of result)
        logger.exception("Failed to compute checksum, falling back to hashing result: %s", e)
        # fallback deterministic-ish alternative (avoid storing module objects)
        checksum_value = str(hash(json.dumps(result, sort_keys=True, default=str)))

    try:
        run_id = upsert_calc_run(db, req.customer_id, req.tariff_version_id, req.start, req.end, checksum_value, result, req.force)
    except ValueError as ve:
        # Missing tariff_version: respond 400 and include the message
        logger.warning("upsert_calc_run failed due to missing tariff/version: %s", ve)
        raise HTTPException(status_code=400, detail=str(ve))
    except IntegrityError as ie:
        logger.exception("Database integrity error while storing calc_run: %s", ie)
        raise HTTPException(status_code=500, detail="Database integrity error while storing calc_run")

    invoice_id = None
    try:
        # Define a due date 14 days from today
        today = date.today()
        due_date = today + timedelta(days=14)
        total_cost_decimal = Decimal(str(result.get("total_cost", 0.0)))

        invoice = Invoice(
            customer_id=req.customer_id,
            calc_run_id=run_id,
            issue_date=today,
            due_date=due_date,
            total_amount=total_cost_decimal
        )
        db.add(invoice)
        db.commit()
        db.refresh(invoice)
        invoice_id = invoice.id
        logger.info(f"API: Created Invoice ID: {invoice_id} for CalcRun ID: {run_id}")
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create Invoice for CalcRun {run_id}: {e}")
        invoice_id = None # Ensure it remains None if creation fails

    logger.info(f"API: Stored calc_run_id: {run_id}")
    # Update the return statement to include the invoice_id
    return {"calc_run_id": run_id, "invoice_id": invoice_id, **result}


# Tariff validation endpoint
@app.post("/validate")
def validate_tariff(tariff: Dict[str, Any]):
    schema_paths: List[str] = []
    # Resolve repository root relative to this file
    repo_root = os.path.abspath(os.path.join(__file__, "..", "..", "..", ".."))
    schema_paths.append(os.path.join(repo_root, "docker", "tariff_schema.json"))
    # Fallback to current/docs if present
    schema_paths.append(os.path.join(repo_root, "current", "docs", "tariff_schema.json"))

    schema = None
    last_err = None
    for spath in schema_paths:
        try:
            with open(spath, "r", encoding="utf-8") as f:
                schema = json.load(f)
                break
        except Exception as e:
            last_err = e

    if schema is None:
        raise HTTPException(status_code=500, detail=f"Tariff schema not found. Last error: {last_err}")

    # JSON Schema validation (Draft-07)
    validator = Draft7Validator(schema)
    errors: List[str] = [f"{e.message} (at {'/'.join([str(p) for p in e.path])})" for e in validator.iter_errors(tariff)]

    # Additional semantic validations beyond schema
    def add_error(msg: str) -> None:
        errors.append(msg)

    # Unique time_bands ids
    try:
        time_bands = tariff.get("time_bands", []) or []
        band_ids = [b.get("id") for b in time_bands if isinstance(b, dict)]
        dup_bands = {bid for bid in band_ids if bid and band_ids.count(bid) > 1}
        if dup_bands:
            add_error(f"Duplicate time_bands.id values: {sorted(list(dup_bands))}")
    except Exception:
        pass

    # Unique components ids and non-empty rate_schedule
    try:
        components = tariff.get("components", []) or []
        comp_ids = [c.get("id") for c in components if isinstance(c, dict)]
        dup_comps = {cid for cid in comp_ids if cid and comp_ids.count(cid) > 1}
        if dup_comps:
            add_error(f"Duplicate components.id values: {sorted(list(dup_comps))}")
        for idx, comp in enumerate(components):
            if isinstance(comp, dict):
                rs = comp.get("rate_schedule")
                if not isinstance(rs, list) or len(rs) == 0:
                    add_error(f"components[{idx}].rate_schedule must be a non-empty array")
                calc_expr = comp.get("calculation")
                if isinstance(calc_expr, str) and calc_expr.strip():
                    expr_err = validate_calculation_ast(calc_expr)
                    if expr_err:
                        add_error(f"components[{idx}].calculation invalid: {expr_err}")
    except Exception:
        pass

    # Validate times ordering 'from' <= 'to' in each time band interval
    try:
        for b_idx, band in enumerate(tariff.get("time_bands", []) or []):
            if not isinstance(band, dict):
                continue
            for t_idx, t in enumerate(band.get("times", []) or []):
                if not isinstance(t, dict):
                    continue
                frm = t.get("from")
                to = t.get("to")
                if isinstance(frm, str) and isinstance(to, str):
                    if frm > to:
                        add_error(f"time_bands[{b_idx}].times[{t_idx}]: 'from' must be <= 'to'")
    except Exception:
        pass

    if errors:
        return {"valid": False, "errors": errors}
    return {"valid": True}

@app.post("/upload-tariff")
def upload_tariff(tariff: Dict[str, Any], db: Session = Depends(get_db)):
    """
    Upload and save a tariff to the database.
    First validates the tariff structure, then saves if valid.
    Returns the tariff_version_id for use in calculations.
    """
    # First validate the tariff
    validation_result = validate_tariff(tariff)
    
    if not validation_result["valid"]:
        raise HTTPException(
            status_code=400, 
            detail=f"Tariff validation failed: {', '.join(validation_result['errors'])}"
        )
    
    # If valid, save to database
    try:

        default_plan = db.execute(select(TariffPlan).where(TariffPlan.name == "default")).scalars().first()
        if default_plan is None:
            default_plan = TariffPlan(name="default", region_id=None, description="Auto-created default tariff plan")
            db.add(default_plan)
            db.commit()
            db.refresh(default_plan)
        
        # Save tariff version referencing default_plan
        tariff_version = TariffVersion(
            # Use default_plan.id if found/created, otherwise fall back to 1
            tariff_plan_id=default_plan.id if default_plan else 1, 
            version=1,
            canonical_json=tariff,
            uploaded_by="api_upload",
            effective_from=datetime.strptime(tariff.get("effective_from", "2024-01-01"), "%Y-%m-%d").date(),
            effective_to=None,
            created_at=datetime.now()
        )

        
        logger.debug(f"Attempting to add tariff with effective_from: {tariff_version.effective_from}") 
        db.add(tariff_version)
        db.commit()
        db.refresh(tariff_version)
        
        new_tariff_id = tariff_version.id 
        
        logger.info(f"Successfully uploaded tariff with ID: {new_tariff_id}")
        
        return JSONResponse(content={
                "success": True,
                "tariff_version_id": new_tariff_id,
                "message": f"Tariff uploaded and saved successfully with ID: {new_tariff_id}"
            }, status_code=200)
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to save tariff: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save tariff: {str(e)}"
        )

# Get most recent bill for customer (no date input needed)
@app.get("/customers/{customer_id}/bills")
def get_customer_bills(
    customer_id: int,
    tariff_version_id: int = Query(...),
    db: Session = Depends(get_db)
):
    """
    Get the most recent bill for a customer.
    Returns the latest calculation result without requiring date inputs.
    """
    # Get the most recent calculation for this customer and tariff
    try:
        from sqlalchemy import select
        row = db.execute(
            select(CalcRun).where(
                CalcRun.customer_id == customer_id,
                CalcRun.tariff_version_id == tariff_version_id
            ).order_by(CalcRun.id.desc())
        ).scalars().first()

        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"No calculations found for customer {customer_id} with tariff version {tariff_version_id}"
            )

        if not row.result_summary_json:
            raise HTTPException(
                status_code=404,
                detail=f"No result data found for calculation {row.id}"
            )

        result = row.result_summary_json.get("result", {})
        
        return {
            "calc_run_id": row.id,
            "customer_id": customer_id,
            "tariff_version_id": tariff_version_id,
            "calculated_at": row.finished_at.isoformat() if row.finished_at else None,
            **result
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in get_customer_bills: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )
        
@app.get("/tariffs/{tariff_version_id}/plans")
def list_tariff_plans(tariff_version_id: int, db: Session = Depends(get_db)):
    """
    Return plan/variant details for a specific tariff_version.
    Each plan contains: plan_key (variant name), description, and the component ids that the plan activates/overrides.
    """
    row = db.get(TariffVersion, tariff_version_id)
    if not row:
        raise HTTPException(status_code=404, detail=f"Tariff version {tariff_version_id} not found")
    cj = row.canonical_json or {}
    meta = cj.get("meta", {}) or {}
    variants = meta.get("variants", {}) or {}

    plans = []
    for key, v in variants.items():
        desc = v.get("description") or ""
        overrides = v.get("overrides", {}) or {}
        comp_overrides = overrides.get("components", []) or []
        component_ids = [c.get("id") for c in comp_overrides if isinstance(c, dict) and c.get("id")]
        # if variant references time_bands, include a short summary flag
        has_timebands = bool(v.get("time_bands"))
        plans.append({
            "plan_key": key,
            "description": desc,
            "component_ids": component_ids,
            "has_timebands": has_timebands,
        })
    return {"tariff_version_id": tariff_version_id, "plans": plans}
        
@app.get("/tariffs")
def list_tariffs(db: Session = Depends(get_db)):
    """
    Return a list of available tariff versions for the frontend.
    Each entry includes tariff_version_id, provider, tariff_code, version (effective_from), and brief meta/variants.
    """
    try:
        rows = db.execute(select(TariffVersion).order_by(TariffVersion.created_at.desc())).scalars().all()
        out = []
        for tv in rows:
            try:
                cj = tv.canonical_json or {}
                provider = cj.get("provider") or cj.get("meta", {}).get("provider") or "Unknown"
                tariff_code = cj.get("tariff_code") or cj.get("code") or None
                version = cj.get("version") or str(tv.version) if getattr(tv, "version", None) else None
                effective_from = None
                eff = cj.get("effective_from") or cj.get("effectiveFrom")
                if eff:
                    effective_from = eff
                # variants: if canonical provides variants, include keys for the frontend
                variants = list((cj.get("meta") or {}).get("variants", {}).keys()) if cj.get("meta") else []
            except Exception:
                provider = "Unknown"
                tariff_code = None
                version = None
                effective_from = None
                variants = []

            out.append({
                "tariff_version_id": tv.id,
                "provider": provider,
                "tariff_code": tariff_code,
                "version": version,
                "effective_from": str(effective_from) if effective_from else None,
                "variants": variants,
            })
        return {"tariffs": out}
    except Exception as e:
        logger.exception("Error listing tariffs: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/demo/start")
def demo_start(db: Session = Depends(get_db)):
    """
    Create (or reuse) a short-lived demo customer and return customer_id.
    Use this id when running the external stream_ingest tool (--customer-id).
    """
    try:
        demo = Customer(name=f"demo-{int(time.time())}")
        db.add(demo)
        db.commit()
        db.refresh(demo)
        return {"customer_id": demo.id}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


class PreviewCalcRequest(BaseModel):
    customer_id: int
    tariff_version_id: int
    start: datetime
    end: datetime
    plan_name: Optional[str] = None
    tariff_override: Optional[Dict[str, Any]] = None

@app.post("/calculate/preview")
def calculate_preview(req: PreviewCalcRequest, db: Session = Depends(get_db)):
    """
    Lightweight preview calculation: calls calculate_bill and returns result without storing calc_run or creating invoice.
    Useful for live chart polling during demo ingestion.
    """
    try:
        # if plan_name provided, merge variant into canonical as in /calculate
        tariff_override = None
        if req.plan_name:
            tv_row = db.get(TariffVersion, req.tariff_version_id)
            if not tv_row:
                raise HTTPException(status_code=404, detail=f"Tariff version {req.tariff_version_id} not found")
            tariff_override = merge_variant_into_tariff(tv_row.canonical_json or {}, req.plan_name)

        result = calculate_bill(db, req.customer_id, req.tariff_version_id, req.start, req.end, tariff_override=tariff_override)
        # don't compute checksum/upsert/invoice here
        return result
    except Exception as e:
        logger.exception("Preview calc failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/demo/ingest/start")
def demo_ingest_start(payload: Optional[Dict[str, Any]] = Body(None), request: Request = None):
    """
    Informational endpoint for demo ingestion.

    Behavior:
      - If env DEMO_INGEST_SPAWN is truthy ("1"/"true"/"yes"), attempt to spawn
        tools/demo_ingest/stream_ingest.py server-side using the same Python interpreter.
      - Otherwise return a CLI string that the client can run on a host that has
        the repository files available.

    NOTE: This does NOT perform any authentication. Only enable DEMO_INGEST_SPAWN
    in trusted dev/test environments.
    """
    payload = payload or {}
    # exact keys accepted from frontend:
    #   customer_id, csv_path, rebase_start, delay_seconds, limit, base, plan_name, tariff_version_id
    customer_id = payload.get("customer_id")
    csv_path = payload.get("csv_path") or "current/src/data/Sample Meter Data.cleaned.csv"
    rebase_start = payload.get("rebase_start")
    delay_seconds = payload.get("delay_seconds", 5)
    limit = payload.get("limit", 288)
    base = payload.get("base") or (str(request.base_url).rstrip('/') if request is not None else "http://127.0.0.1:8000")
    plan_name = payload.get("plan_name")
    tariff_version_id = payload.get("tariff_version_id")

    # Build fallback CLI text (frontend will copy this if spawn not permitted)
    cli = (
        'python3 tools/demo_ingest/stream_ingest.py \\\n'
        f'  --csv "{csv_path}" \\\n'
        f'  --delay {delay_seconds} \\\n'
        f'  --customer-id {customer_id or "<customer-id>"} \\\n'
        f'  --base {base} \\\n'
        f'  --rebase-start "{rebase_start or "2023-01-08T00:00:00+10:00"}" \\\n'
        f'  --limit {limit}'
    )

    # If server-side spawn is not allowed, return CLI fallback (safe)
    spawn_allowed = os.environ.get("DEMO_INGEST_SPAWN", "false").lower() in ("1", "true", "yes")
    if not spawn_allowed:
        return {
            "started": False,
            "message": "Demo ingestion is client-driven on this host. Set DEMO_INGEST_SPAWN=true to enable server-side spawn.",
            "cli": cli,
            "echo": payload
        }

    # Compute repo_root from this file's location.
    # NOTE: current/src/api/main.py -> repo_root is parents[3]
    repo_root = Path(__file__).resolve().parents[3]
    script_rel = Path("tools/demo_ingest/stream_ingest.py")
    script_path = (repo_root / script_rel).resolve()

    if not script_path.exists():
        return {
            "started": False,
            "message": f"Ingest script not found at {script_path}. Run the CLI instead.",
            "cli": cli,
            "echo": payload
        }

    # Build args using same python interpreter used by this process
    python_exec = sys.executable or "python3"
    args = [python_exec, str(script_path), "--csv", csv_path, "--delay", str(delay_seconds)]
    if customer_id is not None:
        args += ["--customer-id", str(customer_id)]
    if rebase_start:
        args += ["--rebase-start", str(rebase_start)]
    if limit:
        args += ["--limit", str(limit)]
    if base:
        args += ["--base", str(base)]

    cli_str = " ".join(shlex.quote(a) for a in args)

    # Prepare log directory: <repo_root>/tmp/demo_ingest_logs
    logs_dir = repo_root / "tmp" / "demo_ingest_logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    stdout_path = logs_dir / f"ingest-{ts}.out"
    stderr_path = logs_dir / f"ingest-{ts}.err"

    # Spawn process detached (writing stdout/stderr to files)
    try:
        out_f = open(stdout_path, "a")
        err_f = open(stderr_path, "a")
        proc = subprocess.Popen(args, stdout=out_f, stderr=err_f, cwd=str(repo_root))
    except Exception as e:
        logger.exception("Failed to spawn ingest script: %s", e)
        return {
            "started": False,
            "message": f"Failed to spawn ingest script: {e}",
            "cli": cli,
            "echo": payload
        }

    # Persist a pid registry at <repo_root>/tmp/demo_ingest_logs/pids.json
    try:
        pids_file = logs_dir / "pids.json"
        existing = {}
        if pids_file.exists():
            try:
                existing = json.loads(pids_file.read_text())
            except Exception:
                existing = {}
        existing[str(proc.pid)] = {
            "started_at": ts,
            "args": args,
            "stdout": str(stdout_path),
            "stderr": str(stderr_path),
            "customer_id": customer_id
        }
        pids_file.write_text(json.dumps(existing, indent=2))
    except Exception:
        logger.exception("Failed to persist pid registry")

    logger.info("Spawned ingest process pid=%s cli=%s", proc.pid, cli_str)

    return {
        "started": True,
        "pid": proc.pid,
        "cli": cli,
        "log_stdout": str(stdout_path),
        "log_stderr": str(stderr_path)
    }
@app.post("/demo/ingest/stop")
def demo_ingest_stop(payload: Dict[str, Any] = Body(...)):
    """
    Stop an ingestion process by pid (body: {"pid": <pid>}) or by customer_id (body: {"customer_id": <id>}).
    """
    repo_root = Path(__file__).resolve().parents[3]
    logs_dir = repo_root / "tmp" / "demo_ingest_logs"
    pids_file = logs_dir / "pids.json"

    pid = payload.get("pid")
    customer_id = payload.get("customer_id")

    if not pids_file.exists():
        return {"stopped": False, "message": "No pid registry found."}

    try:
        data = json.loads(pids_file.read_text())
    except Exception:
        data = {}

    target_pid = None
    if pid:
        target_pid = int(pid)
    elif customer_id:
        # find pid by customer_id
        for p_k, meta in data.items():
            if meta.get("customer_id") == customer_id:
                target_pid = int(p_k)
                break

    if target_pid is None:
        return {"stopped": False, "message": "No matching pid found in registry."}

    try:
        os.kill(target_pid, signal.SIGTERM)
    except ProcessLookupError:
        # already gone; remove from registry
        if str(target_pid) in data:
            del data[str(target_pid)]
            pids_file.write_text(json.dumps(data, indent=2))
        return {"stopped": False, "message": "Process not found (already exited).", "pid": target_pid}
    except PermissionError:
        return {"stopped": False, "message": "Permission denied when stopping pid", "pid": target_pid}
    except Exception as e:
        logger.exception("Failed to stop pid %s: %s", target_pid, e)
        return {"stopped": False, "message": str(e)}

    # remove from pid registry if present
    if str(target_pid) in data:
        del data[str(target_pid)]
        pids_file.write_text(json.dumps(data, indent=2))

    return {"stopped": True, "pid": target_pid}
