#seed.py#
#!/usr/bin/env python3
"""
Seed script for the Energy Cost Database
----------------------------------------
Populates the database with demo data for development and testing.

Creates:
- A region (Demo Region)
- A customer (id=1)
- A tariff plan linked to that region
- A tariff version (JSONB with units & formulas)
- Optional monthly_maxes entries (trend recognition)
"""

import os
from datetime import datetime, timedelta
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

from db_models import Base, Region, Customer, TariffPlan, TariffVersion, MeterReading, MonthlyMax

# --------------------------------------------------
# Database Connection
# --------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/energy")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

# --------------------------------------------------
# Seed Function
# --------------------------------------------------
def seed():
    session = SessionLocal()
    print("Seeding database...")

    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    # ---------- 1. REGION ----------
    region = session.query(Region).filter_by(name="Demo Region").first()
    if not region:
        region = Region(name="Demo Region", loss_factor=0.95)
        session.add(region)
        session.commit()
        print("Added Demo Region")

    # ---------- 2. CUSTOMER ----------
    customer = session.query(Customer).filter_by(id=1).first()
    if not customer:
        customer = Customer(id=1, name="Demo Customer", address="123 Energy St", region_id=region.id)
        session.add(customer)
        session.commit()
        print("Added Demo Customer (id=1)")

    # ---------- 3. TARIFF PLAN ----------
    plan = session.query(TariffPlan).filter_by(plan_name="Demo Plan").first()
    if not plan:
        plan = TariffPlan(
            plan_name="Demo Plan",
            region_id=region.id,
            start_date=datetime.utcnow(),
            end_date=datetime.utcnow() + timedelta(days=365)
        )
        session.add(plan)
        session.commit()
        print("Added Demo Tariff Plan")

    # ---------- 4. TARIFF VERSION (JSONB) ----------
    tariff_version = session.query(TariffVersion).filter_by(version="demo-v1").first()
    if not tariff_version:
        demo_tariff = {
            "unit_definitions": {"energy": "kWh", "demand": "kW"},
            "formulas": {
                "consumption_charge": "kwh_used * 0.25",
                "demand_charge": "max_demand * 10.00"
            },
            "rates": {"peak": 0.30, "offpeak": 0.15},
            "applicability": {"effective_from": "2025-01-01", "effective_to": "2026-01-01"}
        }
        tariff_version = TariffVersion(
            tariff_plan_id=plan.id,
            canonical_json=demo_tariff,
            version="demo-v1",
            uploaded_by="seed",
            effective_from=datetime.utcnow(),
            effective_to=datetime.utcnow() + timedelta(days=365)
        )
        session.add(tariff_version)
        session.commit()
        print(" Added Demo Tariff Version (JSONB)")

    # ---------- 5. METER READINGS ----------
    if session.query(MeterReading).count() == 0:
        print("Generating sample meter readings...")
        base_time = datetime.utcnow() - timedelta(days=30)
        readings = []
        for i in range(720):  # 30 days, hourly
            readings.append(MeterReading(
                customer_id=customer.id,
                timestamp=base_time + timedelta(hours=i),
                kwh_used=round(1.5 + (i % 24) * 0.1, 4)  # simulated pattern
            ))
        session.bulk_save_objects(readings)
        session.commit()
        print(f"Added {len(readings)} Meter Readings")

    # ---------- 6. MONTHLY MAX DEMAND ----------
    current_month = datetime.utcnow().replace(day=1)
    existing_monthly = session.query(MonthlyMax).filter(
        MonthlyMax.customer_id == customer.id,
        MonthlyMax.month == current_month
    ).first()

    if not existing_monthly:
        peak_demand = session.query(func.max(MeterReading.kwh_used)).filter(
            MeterReading.customer_id == customer.id
        ).scalar()
        monthly_max = MonthlyMax(
            customer_id=customer.id,
            month=current_month,
            max_demand_kw=peak_demand or 0
        )
        session.add(monthly_max)
        session.commit()
        print(f"Added Monthly Max Demand for {current_month:%B %Y}")

    session.close()
    print(" Seeding complete! Database is ready for demo.")

# --------------------------------------------------
# Entry Point
# --------------------------------------------------
if __name__ == "__main__":
    try:
        seed()
    except Exception as e:
        print(f"Seeding failed: {e}")
