 # --- Pydantic Models for API request and response validation ---
from pydantic import BaseModel
from datetime import date


class RegionBase(BaseModel):
    region_name: str
    loss_factor: float

class UserBase(BaseModel):
    name: str
    email: str
    address: str

class MeterBase(BaseModel):
    meter_serial: str
    install_date: date
    location: str
    user_id: int

class ClientBase(BaseModel):
    name: str
    region_id: int

class EnergyReadingBase(BaseModel):
    timestamp: date
    kwh_consumed: float
    meter_id: int

class CalcCostBase(BaseModel):
    total_cost_consumption: float
    energy_reading_id: int

class TariffPlanBase(BaseModel):
    supplier: str
    plan_name: str
    start_date: date
    end_date: date
    currency: str

class TimeBlockBase(BaseModel):
    time_range_start: str  # 'HH:MM:SS'
    time_range_end: str
    rate_per_kwh: float
    block_type: str
    tariff_plan_id: int

class StandingChargeBase(BaseModel):
    daily_charge: float
    tariff_plan_id: int

class LossFactorBase(BaseModel):
    region: str
    loss_multiplier: float
    tariff_plan_id: int

class InvoiceBase(BaseModel):
    issue_date: date
    due_date: date
    total_cost: float
    client_id: int
    tariff_plan_id: int

class InvoiceBreakdownItemBase(BaseModel):
    kwh_used: float
    amount: float
    invoice_id: int
    tariff_comp_id: int

class MetreReadingBase(BaseModel):
    timestamp: date
    kwh_used: float
    client_id: int

class TariffCompBase(BaseModel):
    component_name: str
    rate: float
    unit: str
    time_cat: str
    is_peak: bool
    loss_factor: float
