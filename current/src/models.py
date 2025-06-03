# DTOs for system calculation logic
from pydantic import BaseModel
from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, Date, Time, Numeric, DECIMAL
from sqlalchemy.orm import relationship
from .database import Base

class UserDTO(BaseModel):
    id: int
    name: str
    # Only fields needed for calculations
    # No email, address, etc. as they're not used in calculations

class RegionDTO(BaseModel):
    id: int
    region_name: str
    loss_factor: float
    retail_peak_start: int  # Hour of day
    retail_peak_end: int    # Hour of day
    summer_months: List[int]  # List of month numbers (1-12)
    # Only fields needed for loss calculations

class EnergyReadingDTO(BaseModel):
    timestamp: datetime
    kwh_consumed: float
    kva: Optional[float]  # For max demand calculations
    # Only fields needed for energy calculations
    # No meter_id, created_at, etc. as they're not used in calculations

class TariffComponentDTO(BaseModel):
    name: str
    rate: float
    unit: str
    charge_type: str
    loss_factor: Optional[float]
    conditions: Optional[Dict]  # For peak hours and other conditions

class TariffPlanDTO(BaseModel):
    id: int
    plan_name: str
    currency: str
    tariff_components: List[TariffComponentDTO]
    region: RegionDTO
    # Only fields needed for cost calculations
    # No supplier, dates, etc. as they're not used in calculations

class TimeBlockDTO(BaseModel):
    time_range_start: str
    time_range_end: str
    rate_per_kwh: float
    block_type: str
    # Only fields needed for time-based calculations
    # No tariff_plan_id, created_at, etc.

class UnitDefinitionDTO(BaseModel):
    unit: str
    factor: float
    conversion_type: str  # 'static' or 'dynamic'
    factor_function: Optional[str]  # For dynamic conversions (e.g., 'days_in_month')

class FormulaDTO(BaseModel):
    charge_type: str
    expression: str

class InvoiceDTO(BaseModel):
    calculation_date: datetime
    start_date: datetime
    end_date: datetime
    total_amount: float
    details: Dict[str, float]  # Component name to amount mapping

class MeterReading(Base):
    __tablename__ = "meter_readings"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, nullable=False)
    meter_id = Column(String)
    usage_kwh = Column(Numeric(10,3))
    kva = Column(Numeric(10,3))
    category = Column(String)
    zone = Column(String)

class TariffCategory(Base):
    __tablename__ = "tariff_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text)

class TariffComponent(Base):
    __tablename__ = "tariff_components"

    id = Column(Integer, primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey("tariff_categories.id"))
    effective_from = Column(Date)
    rater_per_unit = Column(Numeric(10,6))
    unit_type = Column(String)
    multiplier = Column(Numeric, default=1.0)
    notes = Column(Text)
    unit = Column(Text)
    region = Column(Integer, ForeignKey("regions.regionID"))
    loss_factor = Column(DECIMAL(5,4))

class TariffApplicability(Base):
    __tablename__ = "tariff_applicability"

    id = Column(Integer, primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey("tariff_categories.id"))
    zone = Column(String)
    applicable_start = Column(Time)
    applicable_end = Column(Time)
    days_applicable = Column(Text)

class CostCalculation(Base):
    __tablename__ = "cost_Calculations"

    id = Column(Integer, primary_key=True, index=True)
    reading_id = Column(Integer, ForeignKey("meter_readings.id"))
    tariff_component_id = Column(Integer, ForeignKey("tariff_components.id"))
    calculated_cost = Column(Numeric(10,2))
    calculation_timestamp = Column(DateTime, default=datetime.now)

class MarketOpFee(Base):
    __tablename__ = "market_op_fees"

    id = Column(Integer, primary_key=True, index=True)
    fee_type = Column(String)
    rate = Column(Numeric(10,6))
    unit = Column(String)

class MeterCharge(Base):
    __tablename__ = "meter_charges"

    id = Column(Integer, primary_key=True, index=True)
    charge_amount = Column(Numeric(10,2))
    interval = Column(String)
    effective_from = Column(Date)

class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    company_name = Column(Text)
    contact = Column(Text)
    address = Column(Text)
    region_id = Column(Integer, ForeignKey("regions.regionID"))

class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    period_start = Column(Date)
    period_end = Column(Date)
    total_cost = Column(DECIMAL(12,4))

class InvoiceBreakdown(Base):
    __tablename__ = "invoice_breakdown"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"))
    component_id = Column(Integer, ForeignKey("tariff_components.id"))
    units_used = Column(DECIMAL(10,4))
    cost = Column(DECIMAL(10,4))

class Region(Base):
    __tablename__ = "regions"

    regionID = Column(Integer, primary_key=True, index=True)
    region_name = Column(Text)
    loss_factor = Column(DECIMAL(5,4))
    
    