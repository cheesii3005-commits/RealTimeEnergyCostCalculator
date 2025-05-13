# pip install fastapi uvicorn pydantic

# These Pydantic BaseModels are for request/response validation and serialization
# We can't directly use SQLAlchemy models from models.py because:
# 1. We need to define which fields are required/optional for API requests
# 2. We need to control what data gets exposed in API responses
# 3. Pydantic models handle JSON serialization/deserialization automatically

#  to run:  uvicorn main:app --reload
#    - main refers to this file (main.py)

# 3. Access API docs at:
#    http://127.0.0.1:8000/docs (Swagger UI) - better
#    http://127.0.0.1:8000/redoc (ReDoc)

import models
from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from datetime import date
import uvicorn

app = FastAPI()

# Pydantic models for request/response
class RegionBase(BaseModel):
    name: str
    peak_hours: List[int]
    loss_factor: float = 1.04 # hardcode loss factor for now

class ProviderBase(BaseModel):
    name: str
    type: str

class TariffPlanBase(BaseModel):
    name: str
    provider_id: int
    region_id: int

class TariffComponentBase(BaseModel):
    name: str
    rate: float
    unit: str
    charge_type: str
    season_months: Optional[List[int]]
    conditions: Optional[dict]
    plan_id: int

# Database dependency
def get_db():
    db = models.Session()
    try:
        yield db
    finally:
        db.close()

# Region endpoints
@app.get("/regions/", response_model=List[RegionBase])
def read_regions(db: Session = Depends(get_db)):
    return db.query(models.Region).all()

@app.post("/regions/", response_model=RegionBase)
def create_region(region: RegionBase, db: Session = Depends(get_db)):
    db_region = models.Region(**region.dict())
    db.add(db_region)
    db.commit()
    db.refresh(db_region)
    return db_region

# Provider endpoints
@app.get("/providers/", response_model=List[ProviderBase])
def read_providers(db: Session = Depends(get_db)):
    return db.query(models.Provider).all()

@app.post("/providers/", response_model=ProviderBase)
def create_provider(provider: ProviderBase, db: Session = Depends(get_db)):
    db_provider = models.Provider(**provider.dict())
    db.add(db_provider)
    db.commit()
    db.refresh(db_provider)
    return db_provider

# TariffPlan endpoints
@app.get("/tariff-plans/", response_model=List[TariffPlanBase])
def read_tariff_plans(db: Session = Depends(get_db)):
    return db.query(models.TariffPlan).all()

@app.post("/tariff-plans/", response_model=TariffPlanBase)
def create_tariff_plan(plan: TariffPlanBase, db: Session = Depends(get_db)):
    db_plan = models.TariffPlan(**plan.dict())
    db.add(db_plan)
    db.commit()
    db.refresh(db_plan)
    return db_plan

# TariffComponent endpoints
@app.get("/tariff-components/", response_model=List[TariffComponentBase])
def read_tariff_components(db: Session = Depends(get_db)):
    return db.query(models.TariffComponent).all()

@app.post("/tariff-components/", response_model=TariffComponentBase)
def create_tariff_component(component: TariffComponentBase, db: Session = Depends(get_db)):
    db_component = models.TariffComponent(**component.dict())
    db.add(db_component)
    db.commit()
    db.refresh(db_component)
    return db_component

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
