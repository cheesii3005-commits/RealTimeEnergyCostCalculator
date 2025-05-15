from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, Time,
    Boolean, ForeignKey, DECIMAL
)
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Region(Base):
    __tablename__ = 'regions'
    id = Column(Integer, primary_key=True)
    region_name = Column(String)
    loss_factor = Column(DECIMAL(5, 4))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    clients = relationship("Client", back_populates="region")


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    name = Column(String)
    email = Column(String)
    address = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    meters = relationship("Meter", back_populates="user")


class Meter(Base):
    __tablename__ = 'meters'
    id = Column(Integer, primary_key=True)
    meter_serial = Column(String)
    install_date = Column(DateTime)
    location = Column(String)
    user_id = Column(Integer, ForeignKey('users.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="meters")
    energy_readings = relationship("EnergyReading", back_populates="meter")


class Client(Base):
    __tablename__ = 'clients'
    id = Column(Integer, primary_key=True)
    name = Column(String)
    region_id = Column(Integer, ForeignKey('regions.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    region = relationship("Region", back_populates="clients")


class EnergyReading(Base):
    __tablename__ = 'energy_readings'
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime)
    kwh_consumed = Column(DECIMAL(10, 5))
    meter_id = Column(Integer, ForeignKey('meters.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    meter = relationship("Meter", back_populates="energy_readings")
    calc_cost = relationship("CalcCost", uselist=False, back_populates="energy_reading")


class CalcCost(Base):
    __tablename__ = 'calc_costs'
    id = Column(Integer, primary_key=True)
    total_cost_consumption = Column(DECIMAL(10, 5))
    energy_reading_id = Column(Integer, ForeignKey('energy_readings.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    energy_reading = relationship("EnergyReading", back_populates="calc_cost")


class TariffPlan(Base):
    __tablename__ = 'tariff_plans'
    id = Column(Integer, primary_key=True)
    supplier = Column(String)
    plan_name = Column(String)
    start_date = Column(Date)
    end_date = Column(Date)
    currency = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    time_blocks = relationship("TimeBlock", back_populates="tariff_plan")
    standing_charges = relationship("StandingCharge", back_populates="tariff_plan")
    loss_factors = relationship("LossFactor", back_populates="tariff_plan")


class TimeBlock(Base):
    __tablename__ = 'time_blocks'
    id = Column(Integer, primary_key=True)
    time_range_start = Column(Time)
    time_range_end = Column(Time)
    rate_per_kwh = Column(DECIMAL(10, 5))
    block_type = Column(String)
    tariff_plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    tariff_plan = relationship("TariffPlan", back_populates="time_blocks")


class StandingCharge(Base):
    __tablename__ = 'standing_charges'
    id = Column(Integer, primary_key=True)
    daily_charge = Column(DECIMAL(10, 5))
    tariff_plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    tariff_plan = relationship("TariffPlan", back_populates="standing_charges")


class LossFactor(Base):
    __tablename__ = 'loss_factors'
    id = Column(Integer, primary_key=True)
    region = Column(String)
    loss_multiplier = Column(DECIMAL(5, 3))
    tariff_plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    tariff_plan = relationship("TariffPlan", back_populates="loss_factors")


class Invoice(Base):
    __tablename__ = 'invoices'
    id = Column(Integer, primary_key=True)
    issue_date = Column(Date)
    due_date = Column(Date)
    total_cost = Column(DECIMAL(10, 2))
    client_id = Column(Integer, ForeignKey('clients.id'))
    tariff_plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class InvoiceBreakdownItem(Base):
    __tablename__ = 'invoice_breakdown_items'
    id = Column(Integer, primary_key=True)
    kwh_used = Column(DECIMAL(8, 4))
    amount = Column(DECIMAL(10, 2))
    invoice_id = Column(Integer, ForeignKey('invoices.id'))
    tariff_comp_id = Column(Integer, ForeignKey('tariff_comps.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MetreReading(Base):
    __tablename__ = 'metre_readings'
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime)
    kwh_used = Column(DECIMAL(6, 4))
    client_id = Column(Integer, ForeignKey('clients.id'))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TariffComp(Base):
    __tablename__ = 'tariff_comps'
    id = Column(Integer, primary_key=True)
    component_name = Column(String)
    rate = Column(DECIMAL)
    unit = Column(String)
    time_cat = Column(String)
    is_peak = Column(Boolean)
    loss_factor = Column(DECIMAL(5, 4))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
