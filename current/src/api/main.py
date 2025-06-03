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

from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Dict
from datetime import datetime, date
from decimal import Decimal
import uvicorn 

import db_models, schemas
from database import get_db, engine

db_models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Energy Cost Calculator API")

def convert_to_region_format(db_region, db_tariff_applicability):
    """Convert DB Region to format matching RegionDTO"""
    # Get peak hours and summer months from tariff applicability
    peak_hours = next((ta for ta in db_tariff_applicability if ta.zone == "PEAK"), None)
    summer_months = [12, 1, 2]  # Default summer months if not specified
    
    return {
        "id": db_region.regionID,
        "region_name": db_region.region_name,
        "loss_factor": float(db_region.loss_factor),
        "retail_peak_start": peak_hours.applicable_start.hour if peak_hours else 8,  # Default to 8 AM
        "retail_peak_end": peak_hours.applicable_end.hour if peak_hours else 22,    # Default to 10 PM
        "summer_months": summer_months
    }

def convert_to_tariff_component_format(db_component, db_category):
    """Convert DB TariffComponent to format matching TariffComponentDTO"""
    # Get conditions from tariff applicability
    conditions = {
        "peak_hours": {
            "start": 8,  # Default values if not specified
            "end": 22
        }
    }
    
    return {
        "name": db_category.name,
        "rate": float(db_component.rate_per_unit),
        "unit": db_component.unit,
        "charge_type": db_component.unit_type,  # Using unit_type as charge_type
        "loss_factor": float(db_component.loss_factor) if db_component.loss_factor else None,
        "conditions": conditions
    }

def convert_to_energy_reading_format(db_reading):
    """Convert DB MeterReading to format matching EnergyReadingDTO"""
    return {
        "timestamp": db_reading.timestamp,
        "kwh_consumed": float(db_reading.usage_kwh),
        "kva": float(db_reading.kva) if db_reading.kva else None
    }

@app.post("/calculate/", response_model=schemas.CalculationResult)
def calculate_energy_cost(request: schemas.CalculationRequest, db: Session = Depends(get_db)):
    """
    This endpoint provides all necessary data for the calculation system.
    The actual calculation logic should be handled by the system.
    """
    # Validate customer exists
    customer = db.query(db_models.Customer).filter(db_models.Customer.id == request.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Get all necessary data
    region = db.query(db_models.Region).filter(db_models.Region.regionID == customer.region_id).first()
    if not region:
        raise HTTPException(status_code=404, detail="Region not found")

    # Get tariff applicability for region
    tariff_applicability = db.query(db_models.TariffApplicability).filter(
        db_models.TariffApplicability.zone == region.region_name
    ).all()

    # Get tariff components with their categories
    tariff_components = db.query(db_models.TariffComponent).join(
        db_models.TariffCategory
    ).filter(
        db_models.TariffComponent.region == customer.region_id,
        db_models.TariffComponent.effective_from <= request.end_date
    ).all()

    meter_readings = db.query(db_models.MeterReading).filter(
        db_models.MeterReading.customer_id == request.customer_id,
        db_models.MeterReading.timestamp >= request.start_date,
        db_models.MeterReading.timestamp <= request.end_date
    ).all()

    # Convert to format matching system DTOs
    region_data = convert_to_region_format(region, tariff_applicability)
    tariff_component_data = [
        convert_to_tariff_component_format(comp, comp.category) 
        for comp in tariff_components
    ]
    energy_reading_data = [
        convert_to_energy_reading_format(reading) 
        for reading in meter_readings
    ]

    # Return data in format that matches system DTOs
    return {
        "region": region_data,
        "tariff_components": tariff_component_data,
        "meter_readings": energy_reading_data
    }

# --- Run App ---
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000) 