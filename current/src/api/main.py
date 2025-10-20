from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from sqlalchemy.orm import Session
import sys, os
import json
import logging

from typing import Dict, Any, List
from jsonschema import Draft7Validator
sys.path.append(os.path.abspath(os.path.join(__file__, "..", "..")))

from core.database import get_db
from core.services.calc import calculate_bill, upsert_calc_run
from core.services.checksum import compute_checksum
from core.models import CalcRun, TariffVersion
from core.safe_eval import DEFAULT_FUNCTIONS

import ast

ALLOWED_VAR_NAMES = {
    "total_usage","peak_usage","off_peak_usage","off_peak","offpeak","shoulder_usage","shoulder",
    "max_kva","incentive_kva","rate","loss_factor","days","billing_period_start","billing_period_end"
}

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
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

class CalcStoreRequest(BaseModel):
    customer_id: int
    tariff_version_id: int
    start: datetime
    end: datetime
    force: Optional[bool] = False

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

@app.post("/calculate")
def calculate_and_store(req: CalcStoreRequest, db: Session = Depends(get_db)):
    logger.info(f"API: Calculate request received - customer: {req.customer_id}, tariff: {req.tariff_version_id}, period: {req.start} to {req.end}, force: {req.force}")
    
    # Compute checksum to avoid unnecessary recomputation
    checksum = compute_checksum(db, req.customer_id, req.tariff_version_id, req.start, req.end)
    logger.info(f"API: Computed checksum: {checksum}")
    
    result = calculate_bill(db, req.customer_id, req.tariff_version_id, req.start, req.end)
    logger.info(f"API: Calculation result - total_cost: {result.get('total_cost', 'N/A')}")
    
    run_id = upsert_calc_run(db, req.customer_id, req.tariff_version_id, req.start, req.end, checksum, result, req.force)
    logger.info(f"API: Stored calc_run_id: {run_id}")
    
    return {"calc_run_id": run_id, **result}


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

# Upload tariff endpoint - validates then saves to database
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
        # Create new tariff version
        tariff_version = TariffVersion(
            tariff_plan_id=1,  # You might want to make this dynamic
            version=1,  # Integer version number
            canonical_json=tariff,
            uploaded_by="api_upload",
            effective_from=datetime.strptime(tariff.get("effective_from", "2024-01-01"), "%Y-%m-%d").date(),
            effective_to=None,  # No end date by default
            created_at=datetime.now()
        )
        
        db.add(tariff_version)
        db.commit()
        db.refresh(tariff_version)
        
        logger.info(f"Successfully uploaded tariff with ID: {tariff_version.id}")
        
        return {
            "success": True,
            "tariff_version_id": tariff_version.id,
            "message": "Tariff uploaded and saved successfully"
        }
        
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