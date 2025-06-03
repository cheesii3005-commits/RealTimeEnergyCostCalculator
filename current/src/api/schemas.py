from pydantic import BaseModel
from datetime import datetime, date, time
from typing import Optional, List, Dict
from decimal import Decimal

class MeterReading(BaseModel):
    id: Optional[int]
    timestamp: datetime
    meter_id: str
    usage_kwh: Decimal
    kva: Optional[Decimal]
    category: str
    zone: str
    kwh_consumed: float

class TariffCategory(BaseModel):
    id: Optional[int]
    name: str
    description: Optional[str]

class TariffComponent(BaseModel):
    id: Optional[int]
    category_id: int
    effective_from: date
    rater_per_unit: Decimal
    unit_type: str
    multiplier: Decimal
    notes: Optional[str]
    unit: str
    region: int
    loss_factor: Decimal
    name: str
    rate: float
    charge_type: str
    conditions: Optional[Dict]

class TariffApplicability(BaseModel):
    id: Optional[int]
    category_id: int
    zone: str
    applicable_start: time
    applicable_end: time
    days_applicable: str

class CostCalculation(BaseModel):
    id: Optional[int]
    reading_id: int
    tariff_component_id: int
    calculated_cost: Decimal
    calculation_timestamp: datetime

class MarketOpFee(BaseModel):
    id: Optional[int]
    fee_type: str
    rate: Decimal
    unit: str

class MeterCharge(BaseModel):
    id: Optional[int]
    charge_amount: Decimal
    interval: str
    effective_from: date

class Customer(BaseModel):
    id: Optional[int]
    company_name: str
    contact: str
    address: str
    region_id: int

class Invoice(BaseModel):
    id: Optional[int]
    customer_id: int
    period_start: date
    period_end: date
    total_cost: Decimal

class InvoiceBreakdown(BaseModel):
    id: Optional[int]
    invoice_id: int
    component_id: int
    units_used: Decimal
    cost: Decimal

class Region(BaseModel):
    id: int
    region_name: str
    loss_factor: float
    retail_peak_start: int
    retail_peak_end: int
    summer_months: List[int]

class CalculationRequest(BaseModel):
    customer_id: int
    start_date: datetime
    end_date: datetime

class CalculationResult(BaseModel):
    region: Region
    tariff_components: List[TariffComponent]
    meter_readings: List[MeterReading] 