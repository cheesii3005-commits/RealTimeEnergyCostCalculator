from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, Time,
    ForeignKey, DECIMAL, Text, Numeric
)
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Region(Base):
    __tablename__ = 'regions'
    region_id = Column(Integer, primary_key=True)
    region_name = Column(Text)
    loss_factor = Column(DECIMAL(5,4))
    customers = relationship("Customer", back_populates="region")
    tariff_components = relationship("TariffComponent", back_populates="region")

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
    category_id = Column(Integer, ForeignKey('tariff_categories.id'))
    effective_from = Column(Date)
    rate_per_unit = Column(Numeric(10,6))
    unit_type = Column(String)
    multiplier = Column(Numeric, default=1.0)
    notes = Column(Text)
    unit = Column(Text)
    region_id = Column(Integer, ForeignKey('regions.region_id'))
    loss_factor = Column(DECIMAL(5,4))

    category = relationship("TariffCategory", back_populates="components")
    region = relationship("Region", back_populates="tariff_components")
    cost_calculations = relationship("CostCalculation", back_populates="tariff_component")
    invoice_breakdowns = relationship("InvoiceBreakdown", back_populates="component")

class TariffApplicability(Base):
    __tablename__ = 'tariff_applicability'
    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey('tariff_categories.id'))
    zone = Column(String)
    applicable_start = Column(Time)
    applicable_end = Column(Time)
    days_applicable = Column(Text)

    category = relationship("TariffCategory", back_populates="applicability")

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
