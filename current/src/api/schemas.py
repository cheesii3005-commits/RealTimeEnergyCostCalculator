from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, date, time

# --- GET SCHEMAS ---
class RegionSchema(BaseModel):
    region_id: int
    region_name: str
    loss_factor: float

    class Config:
        from_attributes = True

class CustomerSchema(BaseModel):
    id: int
    company_name: str
    contact: str
    address: str
    region_id: int

    class Config:
        from_attributes = True

class CustomerCreateSchema(BaseModel):
    company_name: str
    contact: str
    address: str
    region_id: int

class MeterReadingSchema(BaseModel):
    id: int
    timestamp: datetime
    meter_id: str
    usage_kwh: float
    kva: float
    category: str
    zone: str
    customer_id: int

    class Config:
        from_attributes = True

class TariffCategorySchema(BaseModel):
    id: int
    name: str
    description: Optional[str]

    class Config:
        from_attributes = True

class TariffComponentSchema(BaseModel):
    id: int
    category_id: int
    effective_from: date
    rate_per_unit: float
    unit_type: str
    multiplier: float
    notes: Optional[str]
    unit: Optional[str]
    region_id: int
    loss_factor: float

    class Config:
        from_attributes = True
        
class TariffComponentWithCategorySchema(BaseModel):
    id: int
    category_id: int
    category_name: str  # JOINED FIELD
    effective_from: date
    rate_per_unit: float
    unit_type: str
    charge_type: str
    multiplier: float
    notes: Optional[str]
    unit: Optional[str]
    region_id: int
    loss_factor: Optional[float] = None # nullable for now

    class Config:
        from_attributes = True
        
class TariffApplicabilitySchema(BaseModel):
    id: int
    category_id: int
    zone: str
    applicable_start: time
    applicable_end: time
    days_applicable: str

    class Config:
        from_attributes = True

class CostCalculationSchema(BaseModel):
    id: int
    reading_id: int
    tariff_component_id: int
    calculated_cost: float
    calculation_timestamp: datetime

    class Config:
        from_attributes = True

class UnitDefinitionSchema(BaseModel):
    id: int
    unit: str
    conversion_type: str
    factor: float
    factor_function: str | None = None
    class Config:
        from_attributes = True

class FormulaSchema(BaseModel):
    id: int
    charge_type: str
    expression: str
    class Config:
        from_attributes = True

class MarketOpFeeSchema(BaseModel):
    id: int
    fee_type: str
    rate: float
    unit: str

    class Config:
        from_attributes = True

class MeterChargeSchema(BaseModel):
    id: int
    charge_amount: float
    interval: str
    effective_from: date

    class Config:
        from_attributes = True

class InvoiceSchema(BaseModel):
    id: int
    customer_id: int
    period_start: date
    period_end: date
    total_cost: float

    class Config:
        from_attributes = True

class InvoiceBreakdownSchema(BaseModel):
    id: int
    invoice_id: int
    component_id: int
    units_used: float
    cost: float

    class Config:
        from_attributes = True

# --- POST SCHEMAS ---
class InvoiceBreakdownCreate(BaseModel):
    component_id: int
    units_used: float
    cost: float

class InvoiceCreate(BaseModel):
    customer_id: int
    period_start: date
    period_end: date
    total_cost: float
    breakdowns: List[InvoiceBreakdownCreate]

class CustomerInvoiceDetailSchema(BaseModel):
    invoice: InvoiceSchema
    breakdowns: List[InvoiceBreakdownSchema]
    tariff_components: List[TariffComponentWithCategorySchema]

    class Config:
        from_attributes = True