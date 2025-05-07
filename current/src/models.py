from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    Date,
    JSON,
    ForeignKey,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship

Base = declarative_base()

# Already defined Region
class Region(Base):
    __tablename__ = 'regions'
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True)
    peak_hours = Column(JSON)       # e.g., [14,15,16,17,18]
    loss_factor = Column(Float)     # e.g., 1.06
    tariff_plans = relationship('TariffPlan', back_populates='region')


# New class Provider
class Provider(Base):
    __tablename__ = 'providers'
    id = Column(Integer, primary_key=True)
    name = Column(String(50))
    type = Column(String(50))  # e.g., "RETAILER" or "GENERATOR"
    tariff_plans = relationship('TariffPlan', back_populates='provider')


# New class TariffPlan
class TariffPlan(Base):
    __tablename__ = 'tariff_plans'
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    provider_id = Column(Integer, ForeignKey('providers.id'))
    region_id = Column(Integer, ForeignKey('regions.id'))
    provider = relationship('Provider', back_populates='tariff_plans')
    region = relationship('Region', back_populates='tariff_plans')
    tariff_components = relationship('TariffComponent', back_populates='plan')


# Existing class TariffComponent, updated to link to TariffPlan
class TariffComponent(Base):
    __tablename__ = 'tariff_components'
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True)         # e.g., "VIC_Peak"
    rate = Column(Float)                              # e.g., 11.5511
    unit = Column(String(20))                         # e.g., "c/kWh"
    charge_type = Column(String(20))                  # e.g., "USAGE", "FIXED", etc.
    season_months = Column(JSON)                      # e.g., [12, 1, 2] for seasonal adjustments
    conditions = Column(JSON)                         # e.g., {"peak_hours": [7,8,9,17,18]} or None
    plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    plan = relationship('TariffPlan', back_populates='tariff_components')


# Already defined Invoice
class Invoice(Base):
    __tablename__ = 'invoices'
    id = Column(Integer, primary_key=True)
    calculation_date = Column(Date)
    total_amount = Column(Float)
    tariff_used = Column(String(100))  # Name of the tariff selected
    details = Column(JSON)             # Store charge breakdown details
    plan_id = Column(Integer, ForeignKey('tariff_plans.id'))

    # (Optional) You can set up a relationship to TariffPlan if needed:
    plan = relationship("TariffPlan")

class UnitDefinition(Base):
    __tablename__ = 'unit_definitions'
    id = Column(Integer, primary_key=True)
    unit = Column(String(20), unique=True)
    conversion_type = Column(String(20))  # static/dynamic
    factor = Column(Float)
    factor_function = Column(String(50))  # days_in_month, etc.

class Formula(Base):
    __tablename__ = 'formulas'
    id = Column(Integer, primary_key=True)
    charge_type = Column(String(20), unique=True)  # usage_peak, fixed, etc.
    expression = Column(String(200))

# Initialize the DB engine and session.
DATABASE_URL = "postgresql+psycopg2://chung:chee7@localhost/test"
engine = create_engine(DATABASE_URL)
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)
