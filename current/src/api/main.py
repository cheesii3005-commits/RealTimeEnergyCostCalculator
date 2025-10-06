from datetime import datetime, date
from typing import Optional, List, Dict, Any

import json
import logging
import os
import sys

from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Optional
from datetime import datetime, date
from decimal import Decimal
import uvicorn 

# Import models and schemas
import db_models
from db_models import (
    Region, Customer, MeterReading, TariffCategory, TariffComponent,
    TariffApplicability, CostCalculation, MarketOpFee,
    MeterCharge, Invoice, InvoiceBreakdown
)
from schemas import (
    # GET SCHEMAS
    RegionSchema, CustomerSchema, MeterReadingSchema, TariffCategorySchema,
    TariffApplicabilitySchema, CostCalculationSchema,
    MarketOpFeeSchema, MeterChargeSchema, InvoiceSchema, InvoiceBreakdownSchema, 
    TariffComponentWithCategorySchema, CustomerInvoiceDetailSchema,     
    # POST SCHEMAS
    InvoiceCreate, InvoiceBreakdownCreate
)

# Optional deps used by specific endpoints below


# Optional deps used by specific endpoints
try:
    from jsonschema import Draft7Validator
except ImportError:
    Draft7Validator = None  # /validate will error gracefully if missing

# ---- Flexible imports so this file works in both layouts ----
# DB session
try:
    from core.database import get_db, engine  # type: ignore
except Exception:
    from database import get_db, engine  # type: ignore

# Models
try:
    import db_models  # local-style
    from db_models import (
        Region, Customer, MeterReading, TariffCategory, TariffComponent,
        TariffApplicability, CostCalculation, MarketOpFee,
        MeterCharge, Invoice, InvoiceBreakdown, UnitDefinition, Formula
    )
except Exception:
    # core-style
    from core import models as db_models  # type: ignore
    from core.models import (  # type: ignore
        Region, Customer, MeterReading, TariffCategory, TariffComponent,
        TariffApplicability, CostCalculation, MarketOpFee,
        MeterCharge, Invoice, InvoiceBreakdown, UnitDefinition, Formula
    )

# Pydantic schemas (if present)
# ---- Schemas (if present) ----
try:
    from schemas import (
        RegionSchema, CustomerSchema, MeterReadingSchema, TariffCategorySchema,
        TariffApplicabilitySchema, CostCalculationSchema,
        MarketOpFeeSchema, MeterChargeSchema, InvoiceSchema, InvoiceBreakdownSchema,
        TariffComponentWithCategorySchema, UnitDefinitionSchema, FormulaSchema,
        InvoiceCreate, CustomerCreateSchema
    )
except Exception:
    # Schemas may not exist in calc-only service; endpoints that need them
    # will still work without response_model typing.
    RegionSchema = CustomerSchema = MeterReadingSchema = TariffCategorySchema = None
    TariffApplicabilitySchema = CostCalculationSchema = None
    MarketOpFeeSchema = MeterChargeSchema = InvoiceSchema = InvoiceBreakdownSchema = None
    TariffComponentWithCategorySchema = UnitDefinitionSchema = FormulaSchema = None
    InvoiceCreate = CustomerCreateSchema = None

# Calculator services (core-style project)
try:
    from core.services.calc import calculate_bill, upsert_calc_run  # type: ignore
    from core.services.checksum import compute_checksum  # type: ignore
except Exception:
    calculate_bill = upsert_calc_run = compute_checksum = None  # endpoints guard on this

# ----- Logging -----
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("api_debug.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# ----- App -----
app = FastAPI(title="Energy Cost Calculator API")

# ====== Calculator + Validation (from dev) ======
from pydantic import BaseModel

class CalcStoreRequest(BaseModel):
    customer_id: int
    tariff_version_id: int
    start: datetime
    end: datetime
    force: Optional[bool] = False

@app.post("/calculate")
def calculate_and_store(req: CalcStoreRequest, db: Session = Depends(get_db)):
    if not (calculate_bill and upsert_calc_run and compute_checksum):
        raise HTTPException(status_code=500, detail="Calculation services not available")

    logger.info(
        "API: Calculate request - customer=%s tariff=%s period=%s..%s force=%s",
        req.customer_id, req.tariff_version_id, req.start, req.end, req.force,
    )

    checksum = compute_checksum(db, req.customer_id, req.tariff_version_id, req.start, req.end)
    logger.info("API: Computed checksum: %s", checksum)

    result = calculate_bill(db, req.customer_id, req.tariff_version_id, req.start, req.end)
    logger.info("API: Calculation result - total_cost: %s", result.get("total_cost", "N/A"))

    run_id = upsert_calc_run(
        db, req.customer_id, req.tariff_version_id, req.start, req.end, checksum, result, req.force
    )
    logger.info("API: Stored calc_run_id: %s", run_id)

    return {"calc_run_id": run_id, **result}

@app.get("/customers/{customer_id}/bills")
def get_bill(customer_id: int, start: datetime, end: datetime, tariff_version_id: int, db: Session = Depends(get_db)):
    # Uses latest stored run for (customer, tariff) or computes if missing
    from sqlalchemy import select
    try:
        from core.models import CalcRun  # type: ignore
    except Exception:
        # If CalcRun isn't available in this layout, compute on demand
        CalcRun = None

    if CalcRun:
        row = db.execute(
            select(CalcRun).where(
                CalcRun.customer_id == customer_id,
                CalcRun.tariff_version_id == tariff_version_id
            ).order_by(CalcRun.id.desc())
        ).scalars().first()
    else:
        row = None

    if not row or not getattr(row, "result_summary_json", None):
        if not (calculate_bill and upsert_calc_run and compute_checksum):
            raise HTTPException(status_code=500, detail="Calculation services not available")
        checksum = compute_checksum(db, customer_id, tariff_version_id, start, end)
        result = calculate_bill(db, customer_id, tariff_version_id, start, end)
        run_id = upsert_calc_run(db, customer_id, tariff_version_id, start, end, checksum, result)
        return {"calc_run_id": run_id, **result}

    return {"calc_run_id": row.id, **row.result_summary_json.get("result", {})}

@app.post("/validate")
def validate_tariff(tariff: Dict[str, Any]):
    # JSON Schema (Draft-07) validation + a few semantic checks
    if Draft7Validator is None:
        raise HTTPException(status_code=500, detail="jsonschema not installed")

    repo_root = os.path.abspath(os.path.join(__file__, "..", "..", "..", ".."))
    schema_paths = [
        os.path.join(repo_root, "docker", "tariff_schema.json"),
        os.path.join(repo_root, "current", "docs", "tariff_schema.json"),
    ]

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

    validator = Draft7Validator(schema)
    errors: List[str] = [
        f"{e.message} (at {'/'.join([str(p) for p in e.path])})" for e in validator.iter_errors(tariff)
    ]

    # Semantic validations
    def add_error(msg: str) -> None:
        errors.append(msg)

    # Duplicate time_bands ids
    try:
        time_bands = tariff.get("time_bands", []) or []
        band_ids = [b.get("id") for b in time_bands if isinstance(b, dict)]
        dup_bands = {bid for bid in band_ids if bid and band_ids.count(bid) > 1}
        if dup_bands:
            add_error(f"Duplicate time_bands.id values: {sorted(list(dup_bands))}")
    except Exception:
        pass

    # Duplicate component ids + non-empty rate_schedule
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

    # Each time interval must satisfy from <= to
    try:
        for b_idx, band in enumerate(tariff.get("time_bands", []) or []):
            if not isinstance(band, dict):
                continue
            for t_idx, t in enumerate(band.get("times", []) or []):
                if not isinstance(t, dict):
                    continue
                frm = t.get("from")
                to = t.get("to")
                if isinstance(frm, str) and isinstance(to, str) and frm > to:
                    add_error(f"time_bands[{b_idx}].times[{t_idx}]: 'from' must be <= 'to'")
    except Exception:
        pass

    if errors:
        return {"valid": False, "errors": errors}
    return {"valid": True}

# ====== CRUD / Query Endpoints (from main) ======

# Create tables if metadata available
try:
    db_models.Base.metadata.create_all(bind=engine)  # type: ignore
except Exception:
    pass

@app.get("/regions", response_model=None if RegionSchema is None else List[RegionSchema])
def get_regions(db: Session = Depends(get_db)):
    return db.query(Region).all()

@app.get("/regions/{region_id}", response_model=None if RegionSchema is None else RegionSchema)
def get_region(region_id: int, db: Session = Depends(get_db)):
    region = db.query(Region).filter(Region.region_id == region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Region not found")
    return region

@app.get("/customers", response_model=None if CustomerSchema is None else List[CustomerSchema])
def get_customers(db: Session = Depends(get_db)):
    return db.query(Customer).all()

@app.post("/customers", response_model=None if CustomerSchema is None else CustomerSchema)
def create_customer(customer: CustomerCreateSchema, db: Session = Depends(get_db)):  # type: ignore
    db_customer = db_models.Customer(
        company_name=customer.company_name,
        contact=customer.contact,
        address=customer.address,
        region_id=customer.region_id
    )
    db.add(db_customer)
    db.commit()
    db.refresh(db_customer)
    return db_customer

@app.get("/meter_readings", response_model=None if MeterReadingSchema is None else List[MeterReadingSchema])
def get_meter_readings(
    customer_id: int = Query(..., description="Customer ID is required"),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(MeterReading).filter(MeterReading.customer_id == customer_id)
    if start:
        start_dt = datetime.combine(start, datetime.min.time())
        query = query.filter(MeterReading.timestamp >= start_dt)
    if end:
        end_dt = datetime.combine(end, datetime.max.time())
        query = query.filter(MeterReading.timestamp <= end_dt)
    return query.all()

@app.get("/tariff_categories", response_model=None if TariffCategorySchema is None else List[TariffCategorySchema])
def get_tariff_categories(db: Session = Depends(get_db)):
    return db.query(TariffCategory).all()

@app.get("/tariff_components", response_model=None if TariffComponentWithCategorySchema is None else List[TariffComponentWithCategorySchema])
def get_tariff_components(region_id: int = Query(...), db: Session = Depends(get_db)):
    results = (
        db.query(
            TariffComponent.id,
            TariffComponent.category_id,
            TariffCategory.name.label("category_name"),
            TariffComponent.effective_from,
            TariffComponent.rate_per_unit,
            TariffComponent.unit_type,
            TariffComponent.multiplier,
            TariffComponent.notes,
            TariffComponent.unit,
            TariffComponent.region_id,
            TariffComponent.loss_factor,
            TariffComponent.charge_type,
        )
        .join(TariffCategory, TariffCategory.id == TariffComponent.category_id)
        .filter(TariffComponent.region_id == region_id)
        .all()
    )
    return results

@app.get("/tariff_applicability", response_model=None if TariffApplicabilitySchema is None else List[TariffApplicabilitySchema])
def get_tariff_applicability(db: Session = Depends(get_db)):
    return db.query(TariffApplicability).all()

@app.get("/cost_calculations", response_model=None if CostCalculationSchema is None else List[CostCalculationSchema])
def get_cost_calculations(db: Session = Depends(get_db)):
    return db.query(CostCalculation).all()

@app.get("/market_op_fees", response_model=None if MarketOpFeeSchema is None else List[MarketOpFeeSchema])
def get_market_op_fees(db: Session = Depends(get_db)):
    return db.query(MarketOpFee).all()

@app.get("/meter_charges", response_model=None if MeterChargeSchema is None else List[MeterChargeSchema])
def get_meter_charges(db: Session = Depends(get_db)):
    return db.query(MeterCharge).all()

@app.get("/invoices", response_model=None if InvoiceSchema is None else List[InvoiceSchema])
def get_invoices(db: Session = Depends(get_db)):
    return db.query(Invoice).all()

@app.get("/invoices/{customer_id}", response_model=None if InvoiceSchema is None else List[InvoiceSchema])
def get_invoices_for_customer(customer_id: int, db: Session = Depends(get_db)):
    invoices = db.query(Invoice).filter(Invoice.customer_id == customer_id).all()
    if not invoices:
        raise HTTPException(status_code=404, detail="No invoices found for this customer")
    return invoices

@app.get("/invoice_breakdowns", response_model=None if InvoiceBreakdownSchema is None else List[InvoiceBreakdownSchema])
def get_invoice_breakdowns(db: Session = Depends(get_db)):
    return db.query(InvoiceBreakdown).all()

@app.get("/customer/{customer_id}/invoice-details", response_model=CustomerInvoiceDetailSchema)
def get_customer_invoice_details(customer_id: int, db: Session = Depends(get_db)):
    # Get the latest invoice for the customer
    invoice = db.query(Invoice).filter(Invoice.customer_id == customer_id).order_by(Invoice.period_end.desc()).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="No invoice found for this customer")
    
    # Get invoice breakdowns
    breakdowns = db.query(InvoiceBreakdown).filter(InvoiceBreakdown.invoice_id == invoice.id).all()
    
    # Get customer's region
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    
    # Get tariff components for the customer's region
    tariff_components = (
        db.query(
            TariffComponent.id,
            TariffComponent.category_id,
            TariffCategory.name.label("category_name"),
            TariffComponent.effective_from,
            TariffComponent.rate_per_unit,
            TariffComponent.unit_type,
            TariffComponent.multiplier,
            TariffComponent.notes,
            TariffComponent.unit,
            TariffComponent.region_id,
            TariffComponent.loss_factor,
        )
        .join(TariffCategory, TariffCategory.id == TariffComponent.category_id)
        .filter(TariffComponent.region_id == customer.region_id)
        .all()
    )
    
    return {
        "invoice": invoice,
        "breakdowns": breakdowns,
        "tariff_components": tariff_components
    }

# Supplementary lookup endpoints from dev branch
@app.get("/unit_definitions", response_model=List[UnitDefinitionSchema])
def get_unit_definitions(db: Session = Depends(get_db)):
    return db.query(UnitDefinition).all()

@app.get("/formulas", response_model=None if FormulaSchema is None else List[FormulaSchema])
def get_formulas(db: Session = Depends(get_db)):
    return db.query(Formula).all()


@app.post("/invoices")
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db)):  # type: ignore
    if not db.query(Customer).filter_by(id=payload.customer_id).first():
        raise HTTPException(status_code=404, detail="Customer not found")

    new_invoice = Invoice(
        customer_id=payload.customer_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        total_cost=payload.total_cost
    )
    db.add(new_invoice)
    db.flush()

    for b in payload.breakdowns:
        if not db.query(TariffComponent).filter_by(id=b.component_id).first():
            raise HTTPException(status_code=400, detail=f"Component ID {b.component_id} does not exist")
        db.add(InvoiceBreakdown(
            invoice_id=new_invoice.id,
            component_id=b.component_id,
            units_used=b.units_used,
            cost=b.cost
        ))

    db.commit()
    return {"message": "Invoice and breakdowns created", "invoice_id": new_invoice.id}

# ---- Run App (optional) ----
if __name__ == "__main__":
    try:
        import uvicorn  # defer import for environments without it
        uvicorn.run(app, host="0.0.0.0", port=8000)
    except Exception as e:
        logger.error("Failed to launch uvicorn: %s", e)
