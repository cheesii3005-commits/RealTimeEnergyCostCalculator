from fastapi import FastAPI, Depends, HTTPException, Query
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

class CalcStoreRequest(BaseModel):
    customer_id: int
    tariff_version_id: int
    start: datetime
    end: datetime
    force: Optional[bool] = False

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

@app.get("/customers/{customer_id}/bills")
def get_bill(customer_id: int, start: datetime, end: datetime, tariff_version_id: int, db: Session = Depends(get_db)):
    # Return last stored calc_run for the inputs if available
    from sqlalchemy import select
    from core.models import CalcRun
    row = db.execute(
        select(CalcRun).where(
            CalcRun.customer_id == customer_id,
            CalcRun.tariff_version_id == tariff_version_id
        ).order_by(CalcRun.id.desc())
    ).scalars().first()

    if not row or not row.result_summary_json:
        # fallback: compute & store now
        checksum = compute_checksum(db, customer_id, tariff_version_id, start, end)
        result = calculate_bill(db, customer_id, tariff_version_id, start, end)
        run_id = upsert_calc_run(db, customer_id, tariff_version_id, start, end, checksum, result)
        return {"calc_run_id": run_id, **result}

    return {"calc_run_id": row.id, **row.result_summary_json.get("result", {})}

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