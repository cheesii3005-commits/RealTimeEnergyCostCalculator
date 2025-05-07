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
    retail_peak_start = Column(Integer)  # Start hour of retail peak
    retail_peak_end = Column(Integer)    # End hour of retail peak
    network_peak_hours = Column(JSON)    # List of network peak hours
    loss_factor = Column(Float)          # Loss factor for the region
    summer_months = Column(JSON)         # List of summer months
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
    name = Column(String(100), unique=True)
    rate = Column(Float)
    unit = Column(String(20))
    charge_type = Column(String(20))
    season_months = Column(JSON)
    conditions = Column(JSON)
    plan_id = Column(Integer, ForeignKey('tariff_plans.id'))
    plan = relationship('TariffPlan', back_populates='tariff_components')
    loss_factor = Column(Float, default=1.0)  # Add this line


# Already defined Invoice
class Invoice(Base):
    __tablename__ = 'invoices'
    id = Column(Integer, primary_key=True)
    calculation_date = Column(Date)
    start_date = Column(Date)  # Ensure this column exists
    end_date = Column(Date)    # Ensure this column exists
    total_amount = Column(Float)
    tariff_used = Column(String(100))  # Name of the tariff selected
    details = Column(JSON)             # Store charge breakdown details
    plan_id = Column(Integer, ForeignKey('tariff_plans.id'))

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
