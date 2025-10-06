from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, 
    ForeignKey, DECIMAL, Text, Numeric
)
from sqlalchemy.orm import declarative_base, relationship, synonym
from datetime import datetime, time

Base = declarative_base()

class Region(Base):
    __tablename__ = 'regions'
    region_id = Column(Integer, primary_key=True)
    region_name = Column(Text, nullable=False)
    # alias for loader `.filter_by(name=...)`
    name = synonym('region_name')

    loss_factor = Column(DECIMAL(5,4))
    # store peak hours as integer hours
    retail_peak_start = Column(Integer)
    retail_peak_end   = Column(Integer)
    network_peak_hours = Column(Text)  # JSON string or comma-separated
    summer_months      = Column(Text)

    customers = relationship("Customer", back_populates="region")
    tariff_components = relationship("TariffComponent", back_populates="region")
    providers = relationship("Provider", back_populates="region")
    tariff_plans = relationship("TariffPlan", back_populates="region")

class Customer(Base):
    __tablename__ = 'customers'
    id = Column(Integer, primary_key=True)
    company_name = Column(Text)
    contact = Column(Text)
    address = Column(Text)
    region_id = Column(Integer, ForeignKey('regions.region_id'))
    region = relationship("Region", back_populates="customers")
    meter_readings = relationship("MeterReading", back_populates="customer")
    invoices = relationship("Invoice", back_populates="customer")

class MeterReading(Base):
    __tablename__ = 'meter_readings'
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False)
    meter_id = Column(String)
    usage_kwh = Column(Numeric(10,3))
    kva = Column(Numeric(10,3))
    category = Column(String)
    zone = Column(String)
    customer_id = Column(Integer, ForeignKey('customers.id'))
    customer = relationship("Customer", back_populates="meter_readings")
    cost_calculations = relationship("CostCalculation", back_populates="reading")

class TariffCategory(Base):
    __tablename__ = 'tariff_categories'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    components = relationship("TariffComponent", back_populates="category")
    applicability = relationship("TariffApplicability", back_populates="category")

class TariffComponent(Base):
    __tablename__ = 'tariff_components'
    id = Column(Integer, primary_key=True)
    name = Column(Text, nullable=False)
    category_id = Column(Integer, ForeignKey('tariff_categories.id'))
    effective_from = Column(Date)
    rate_per_unit = Column(Numeric(10,6))
    rate = synonym('rate_per_unit')
    unit_type = Column(String)
    charge_type = Column(String)
    multiplier = Column(Numeric, default=1.0)
    notes = Column(Text)
    unit = Column(Text)
    region_id = Column(Integer, ForeignKey('regions.region_id'))
    loss_factor = Column(DECIMAL(5,4))
    tariff_plan_id = Column(Integer, ForeignKey('tariff_plans.id'), nullable=False)

    category = relationship("TariffCategory", back_populates="components")
    region = relationship("Region", back_populates="tariff_components")
    tariff_plan = relationship("TariffPlan", back_populates="components")
    cost_calculations = relationship("CostCalculation", back_populates="tariff_component")
    invoice_breakdowns = relationship("InvoiceBreakdown", back_populates="component")

class TariffApplicability(Base):
    __tablename__ = 'tariff_applicability'
    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey('tariff_categories.id'))
    zone = Column(String)
    applicable_start = Column(String)
    applicable_end = Column(String)
    days_applicable = Column(Text)

    category = relationship("TariffCategory", back_populates="applicability")

class UnitDefinition(Base):
    __tablename__ = 'unit_definitions'
    id = Column(Integer, primary_key=True)
    unit = Column(String(20), unique=True, nullable=False)
    conversion_type = Column(String(20), nullable=False)
    factor = Column(Numeric(12,6), nullable=False, default=1.0)
    factor_function = Column(String(50))

class Formula(Base):
    __tablename__ = 'formulas'
    id = Column(Integer, primary_key=True)
    charge_type = Column(String(20), unique=True, nullable=False)
    expression = Column(Text, nullable=False)

class Provider(Base):
    __tablename__ = 'providers'
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    type = Column(String, nullable=False)
    region_id = Column(Integer, ForeignKey('regions.region_id'))
    region = relationship("Region", back_populates="providers")
    tariff_plans = relationship("TariffPlan", back_populates="provider")

class TariffPlan(Base):
    __tablename__ = 'tariff_plans'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)

    provider_id = Column(Integer, ForeignKey('providers.id'))
    region_id   = Column(Integer, ForeignKey('regions.region_id'))

    provider = relationship("Provider", back_populates="tariff_plans")
    region   = relationship("Region", back_populates="tariff_plans")
    components = relationship("TariffComponent", back_populates="tariff_plan")

class CostCalculation(Base):
    __tablename__ = 'cost_calculations'
    id = Column(Integer, primary_key=True)
    reading_id = Column(Integer, ForeignKey('meter_readings.id'))
    tariff_component_id = Column(Integer, ForeignKey('tariff_components.id'))
    calculated_cost = Column(Numeric(10,2))
    calculation_timestamp = Column(DateTime, default=datetime.utcnow)

    reading = relationship("MeterReading", back_populates="cost_calculations")
    tariff_component = relationship("TariffComponent", back_populates="cost_calculations")

class MarketOpFee(Base):
    __tablename__ = 'market_op_fees'
    id = Column(Integer, primary_key=True)
    fee_type = Column(String)
    rate = Column(Numeric(10,6))
    unit = Column(String)

class MeterCharge(Base):
    __tablename__ = 'meter_charges'
    id = Column(Integer, primary_key=True)
    charge_amount = Column(Numeric(10,2))
    interval = Column(String)
    effective_from = Column(Date)

class Invoice(Base):
    __tablename__ = 'invoices'
    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey('customers.id'))
    period_start = Column(Date)
    period_end = Column(Date)
    total_cost = Column(DECIMAL(12,4))

    customer = relationship("Customer", back_populates="invoices")
    breakdowns = relationship("InvoiceBreakdown", back_populates="invoice")

class InvoiceBreakdown(Base):
    __tablename__ = 'invoice_breakdown'
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, ForeignKey('invoices.id'))
    component_id = Column(Integer, ForeignKey('tariff_components.id'))
    units_used = Column(DECIMAL(10,4))
    cost = Column(DECIMAL(10,4))

    invoice = relationship("Invoice", back_populates="breakdowns")
    component = relationship("TariffComponent", back_populates="invoice_breakdowns")
