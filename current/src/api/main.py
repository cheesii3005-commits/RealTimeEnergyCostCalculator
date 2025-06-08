# pip install fastapi uvicorn pydantic

# These Pydantic BaseModels are for request/response validation and serialization
# We can't directly use SQLAlchemy models from models.py because:
# 1. We need to define which fields are required/optional for API requests
# 2. We need to control what data gets exposed in API responses
# 3. Pydantic models handle JSON serialization/deserialization automatically

# Run with:  uvicorn main:app --reload
#    - main refers to this file (main.py)
# Access API docs at:
#    http://127.0.0.1:8000/docs (Swagger UI)

from fastapi import FastAPI, HTTPException, Depends, Query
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

# Import database
from database import get_db, engine

# Create all tables
db_models.Base.metadata.create_all(bind=engine)

# Initialize FastAPI app
app = FastAPI(title="Energy Cost Calculator API")


# @app.post("/calculate/", response_model=schemas.CalculationResult)
# def calculate_energy_cost(request: schemas.CalculationRequest, db: Session = Depends(get_db)):
#     """
#     This endpoint provides all necessary data for the calculation system.
#     The actual calculation logic should be handled by the system.
#     """
#     # Validate customer exists
#     customer = db.query(db_models.Customer).filter(db_models.Customer.id == request.customer_id).first()
#     if not customer:
#         raise HTTPException(status_code=404, detail="Customer not found")

#     # Get all necessary data
#     region = db.query(db_models.Region).filter(db_models.Region.regionID == customer.region_id).first()
#     if not region:
#         raise HTTPException(status_code=404, detail="Region not found")

#     # Get tariff applicability for region
#     tariff_applicability = db.query(db_models.TariffApplicability).filter(
#         db_models.TariffApplicability.zone == region.region_name
#     ).all()

#     # Get tariff components with their categories
#     tariff_components = db.query(db_models.TariffComponent).join(
#         db_models.TariffCategory
#     ).filter(
#         db_models.TariffComponent.region == customer.region_id,
#         db_models.TariffComponent.effective_from <= request.end_date
#     ).all()

#     meter_readings = db.query(db_models.MeterReading).filter(
#         db_models.MeterReading.customer_id == request.customer_id,
#         db_models.MeterReading.timestamp >= request.start_date,
#         db_models.MeterReading.timestamp <= request.end_date
#     ).all()

#     # Convert to format matching system DTOs
#     region_data = convert_to_region_format(region, tariff_applicability)
#     tariff_component_data = [
#         convert_to_tariff_component_format(comp, comp.category) 
#         for comp in tariff_components
#     ]
#     energy_reading_data = [
#         convert_to_energy_reading_format(reading) 
#         for reading in meter_readings
#     ]

#     # Return data in format that matches system DTOs
#     return {
#         "region": region_data,
#         "tariff_components": tariff_component_data,
#         "meter_readings": energy_reading_data
#     }

### --- GET ENDPOINTS ---
@app.get("/regions", response_model=List[RegionSchema])
def get_regions(db: Session = Depends(get_db)):
    return db.query(Region).all()

@app.get("/regions/{region_id}", response_model=RegionSchema)
def get_region(region_id: int, db: Session = Depends(get_db)):
    region = db.query(Region).filter(Region.region_id == region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Region not found")
    return region

@app.get("/customers", response_model=List[CustomerSchema])
def get_customers(db: Session = Depends(get_db)):
    return db.query(Customer).all()

@app.get("/meter_readings", response_model=List[MeterReadingSchema])
def get_meter_readings(
    customer_id: int = Query(..., description="Customer ID is required"),
    # Optional (will fetch last 30 days if no start date is provided)
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(MeterReading).filter(MeterReading.customer_id == customer_id)
    if start:
        query = query.filter(MeterReading.timestamp >= start)
    if end:
        query = query.filter(MeterReading.timestamp <= end)
    return query.all()


@app.get("/tariff_categories", response_model=List[TariffCategorySchema])
def get_tariff_categories(db: Session = Depends(get_db)):
    return db.query(TariffCategory).all()

@app.get("/tariff_components", response_model=List[TariffComponentWithCategorySchema])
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
        )
        .join(TariffCategory, TariffCategory.id == TariffComponent.category_id)
        .filter(TariffComponent.region_id == region_id)
        .all()
    )
    return results

@app.get("/tariff_applicability", response_model=List[TariffApplicabilitySchema])
def get_tariff_applicability(db: Session = Depends(get_db)):
    return db.query(TariffApplicability).all()

@app.get("/cost_calculations", response_model=List[CostCalculationSchema])
def get_cost_calculations(db: Session = Depends(get_db)):
    return db.query(CostCalculation).all()

@app.get("/market_op_fees", response_model=List[MarketOpFeeSchema])
def get_market_op_fees(db: Session = Depends(get_db)):
    return db.query(MarketOpFee).all()

@app.get("/meter_charges", response_model=List[MeterChargeSchema])
def get_meter_charges(db: Session = Depends(get_db)):
    return db.query(MeterCharge).all()

# NOTE: Should probably MERGE invoice table with invoice_breakdown table
@app.get("/invoices", response_model=List[InvoiceSchema])
def get_invoices(db: Session = Depends(get_db)):
    return db.query(Invoice).all()

@app.get("/invoices/{customer_id}", response_model=List[InvoiceSchema])
def get_invoices(customer_id: int, db: Session = Depends(get_db)):
    invoices = db.query(Invoice).filter(Invoice.customer_id == customer_id).all()
    if not invoices:
        raise HTTPException(status_code=404, detail="No invoices found for this customer")
    return invoices
    
@app.get("/invoice_breakdowns", response_model=List[InvoiceBreakdownSchema])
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

### --- POST ENDPOINTS ---
@app.post("/invoices")
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db)):
    if not db.query(Customer).filter_by(id=payload.customer_id).first():
        raise HTTPException(status_code=404, detail="Customer not found")
    # Step 1: Create invoice
    new_invoice = Invoice(
        customer_id=payload.customer_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        total_cost=payload.total_cost
    )
    db.add(new_invoice)
    db.flush()  # ensures new_invoice.id is available

    # Step 2: Create breakdowns
    for b in payload.breakdowns:
        if not db.query(TariffComponent).filter_by(id=b.component_id).first():
            raise HTTPException(
                status_code=400,
                detail=f"Component ID {b.component_id} does not exist"
            )
        db.add(InvoiceBreakdown(
            invoice_id=new_invoice.id,
            component_id=b.component_id,
            units_used=b.units_used,
            cost=b.cost
        ))

    db.commit()
    return {"message": "Invoice and breakdowns created", "invoice_id": new_invoice.id}
# --- Run App ---
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000) 