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
from typing import List, Optional
import uvicorn

from database import get_db  # database.py (DB session dependency)
import db_models # db_models.py (sqlalchemy models)
from schemas import * # schemas.py (pydantic models for api responses/requests)


app = FastAPI()

# --- Endpoints ---

@app.get("/regions/", response_model=List[RegionBase])
def read_regions(db: Session = Depends(get_db)):
    return db.query(db_models.Region).all()

@app.post("/regions/", response_model=RegionBase)
def create_region(region: RegionBase, db: Session = Depends(get_db)):
    db_obj = db_models.Region(**region.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/users/", response_model=List[UserBase])
def read_users(db: Session = Depends(get_db)):
    return db.query(db_models.User).all()

@app.post("/users/", response_model=UserBase)
def create_user(user: UserBase, db: Session = Depends(get_db)):
    db_obj = db_models.User(**user.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/meters/", response_model=List[MeterBase])
def read_meters(db: Session = Depends(get_db)):
    return db.query(db_models.Meter).all()

@app.post("/meters/", response_model=MeterBase)
def create_meter(meter: MeterBase, db: Session = Depends(get_db)):
    db_obj = db_models.Meter(**meter.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/clients/", response_model=List[ClientBase])
def read_clients(db: Session = Depends(get_db)):
    return db.query(db_models.Client).all()

@app.post("/clients/", response_model=ClientBase)
def create_client(client: ClientBase, db: Session = Depends(get_db)):
    db_obj = db_models.Client(**client.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/energy-readings/", response_model=List[EnergyReadingBase])
def read_energy_readings(db: Session = Depends(get_db)):
    return db.query(db_models.EnergyReading).all()

@app.post("/energy-readings/", response_model=EnergyReadingBase)
def create_energy_reading(reading: EnergyReadingBase, db: Session = Depends(get_db)):
    db_obj = db_models.EnergyReading(**reading.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/calc-costs/", response_model=List[CalcCostBase])
def read_calc_costs(db: Session = Depends(get_db)):
    return db.query(db_models.CalcCost).all()

@app.post("/calc-costs/", response_model=CalcCostBase)
def create_calc_cost(cost: CalcCostBase, db: Session = Depends(get_db)):
    db_obj = db_models.CalcCost(**cost.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/tariff-plans/", response_model=List[TariffPlanBase])
def read_tariff_plans(db: Session = Depends(get_db)):
    return db.query(db_models.TariffPlan).all()

@app.post("/tariff-plans/", response_model=TariffPlanBase)
def create_tariff_plan(plan: TariffPlanBase, db: Session = Depends(get_db)):
    db_obj = db_models.TariffPlan(**plan.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/time-blocks/", response_model=List[TimeBlockBase])
def read_time_blocks(db: Session = Depends(get_db)):
    return db.query(db_models.TimeBlock).all()

@app.post("/time-blocks/", response_model=TimeBlockBase)
def create_time_block(block: TimeBlockBase, db: Session = Depends(get_db)):
    db_obj = db_models.TimeBlock(**block.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/standing-charges/", response_model=List[StandingChargeBase])
def read_standing_charges(db: Session = Depends(get_db)):
    return db.query(db_models.StandingCharge).all()

@app.post("/standing-charges/", response_model=StandingChargeBase)
def create_standing_charge(charge: StandingChargeBase, db: Session = Depends(get_db)):
    db_obj = db_models.StandingCharge(**charge.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/loss-factors/", response_model=List[LossFactorBase])
def read_loss_factors(db: Session = Depends(get_db)):
    return db.query(db_models.LossFactor).all()

@app.post("/loss-factors/", response_model=LossFactorBase)
def create_loss_factor(loss: LossFactorBase, db: Session = Depends(get_db)):
    db_obj = db_models.LossFactor(**loss.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/invoices/", response_model=List[InvoiceBase])
def read_invoices(db: Session = Depends(get_db)):
    return db.query(db_models.Invoice).all()

@app.post("/invoices/", response_model=InvoiceBase)
def create_invoice(invoice: InvoiceBase, db: Session = Depends(get_db)):
    db_obj = db_models.Invoice(**invoice.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/invoice-breakdowns/", response_model=List[InvoiceBreakdownItemBase])
def read_invoice_breakdowns(db: Session = Depends(get_db)):
    return db.query(db_models.InvoiceBreakdownItem).all()

@app.post("/invoice-breakdowns/", response_model=InvoiceBreakdownItemBase)
def create_invoice_breakdown(item: InvoiceBreakdownItemBase, db: Session = Depends(get_db)):
    db_obj = db_models.InvoiceBreakdownItem(**item.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/metre-readings/", response_model=List[MetreReadingBase])
def read_metre_readings(db: Session = Depends(get_db)):
    return db.query(db_models.MetreReading).all()

@app.post("/metre-readings/", response_model=MetreReadingBase)
def create_metre_reading(reading: MetreReadingBase, db: Session = Depends(get_db)):
    db_obj = db_models.MetreReading(**reading.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

@app.get("/tariff-comps/", response_model=List[TariffCompBase])
def read_tariff_comps(db: Session = Depends(get_db)):
    return db.query(db_models.TariffComp).all()

@app.post("/tariff-comps/", response_model=TariffCompBase)
def create_tariff_comp(comp: TariffCompBase, db: Session = Depends(get_db)):
    db_obj = db_models.TariffComp(**comp.dict())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj

# --- Run App ---
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)