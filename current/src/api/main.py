from fastapi import FastAPI, Depends, HTTPException, Query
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

from sqlalchemy import select, func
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
        # parse kwh
        try:
            kwh = Decimal(str(raw_usage).strip())
        except Exception:
            try:
                kwh = Decimal(str(float(raw_usage)))
            except Exception:
                continue

        mr = MeterReading(customer_id=customer.id, timestamp=ts, kwh_used=kwh)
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
    # parse timestamp robustly
    try:
        ts = _dt_parser.parse(payload.timestamp)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid timestamp: {payload.timestamp}")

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

    # Pass tariff_override into calculate_bill — update calculate_bill signature to accept this optional override.
    # If calculate_bill doesn't yet accept an override you'll need to add it as described below.
    result = calculate_bill(db, req.customer_id, req.tariff_version_id, req.start, req.end, tariff_override=tariff_override)
    logger.info(f"API: Calculation result - total_cost: {result.get('total_cost', 'N/A')}")

    effective_end = req.end
    demo_max_ts = None
    if getattr(req, "demo_live", False):
        try:
            # Query DB for latest timestamp for this customer
            row = db.execute(
                select(func.max(MeterReading.timestamp)).where(MeterReading.customer_id == req.customer_id)
            ).scalar_one_or_none()
            if row is not None:
                demo_max_ts = row  # this will be a datetime
                # Use the earlier of requested end and latest ingested reading
                if demo_max_ts < effective_end:
                    effective_end = demo_max_ts
                    logger.info(f"demo_live: capping requested end {req.end} -> {effective_end} based on latest ingested reading")
            else:
                # no readings yet; effective_end becomes start (makes calculation return 0 rows)
                effective_end = req.start
                logger.info("demo_live: no readings found for customer; effective_end set to start")
        except Exception as e:
            logger.exception("demo_live: failed to compute latest ingested timestamp, proceeding with requested end: %s", e)

    # Call the calculation with adjusted end
    result = calculate_bill(
        db,
        req.customer_id,
        req.tariff_version_id,
        req.start,
        effective_end,
        tariff_override=tariff_override
    )
    # Optionally attach info about demo cap
    if demo_max_ts is not None:
        result["_demo_latest_ingested_ts"] = demo_max_ts.isoformat()
        result["_demo_effective_end"] = effective_end.isoformat()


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