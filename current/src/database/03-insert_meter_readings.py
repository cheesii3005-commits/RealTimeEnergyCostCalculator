import pandas as pd
import sys
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
# Add project root to path so api.db_models works
sys.path.append(str(Path(__file__).resolve().parents[1]))
from api.db_models import MeterReading
from datetime import datetime



# --- CONFIG ---
DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/energy_database"
EXCEL_FILE = "/home/chee7/Swinburne/Sem5/COS40005/COS40005---Capstone-A/current/data/Sample Meter Data.xlsx"

# --- SETUP ---
engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)
session = Session()

# --- LOAD DATA ---
df = pd.read_excel(EXCEL_FILE)

# Rename for clarity and access
df.rename(columns={
    "ReadingDateTime": "timestamp",
    "E (Usage kWh)": "usage_kwh",
    "KVA": "kva"
}, inplace=True)

# --- CLEAN & TRANSFORM ---
readings = []
for _, row in df.iterrows():
    if pd.isna(row["timestamp"]) or pd.isna(row["usage_kwh"]):
        continue

    readings.append(MeterReading(
        timestamp=pd.to_datetime(row["timestamp"]),
        meter_id="XYZ123",
        usage_kwh=round(row["usage_kwh"], 3),
        kva=round(row["kva"], 3) if not pd.isna(row["kva"]) else None,
        category="General",
        zone="VIC",
        customer_id=1
    ))

# --- INSERT ---
session.bulk_save_objects(readings)
session.commit()
print(f"✅ Inserted {len(readings)} meter readings for customer 1.")
