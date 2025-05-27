"""
Sample Data Generator for Real-Time Energy Cost Calculator

Instructions:
1. Install dependencies (run these commands in your terminal):
   pip install pandas numpy faker sqlalchemy psycopg2

2. Adjust database credentials and settings as needed.

3. Run this script to generate sample data, apply dummy tariffs, and export results.
"""

from faker import Faker
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import random

# Column map for consistent naming
column_map = {
    "usage": "E (Usage kWh)",
    "kva": "KVA",
    "quality": "Quality",
    "condition": "Condition",
    "timestamp": "ReadingDateTime"
}

def generate_usage_data(
    start_date: str,
    end_date: str,
    interval_min: int = 15,
    missing_prob: float = 0.1,
    season: str = "summer"
) -> pd.DataFrame:
    """
    Generate synthetic meter data with configurable parameters
    """
    faker = Faker()
    season_multiplier = 1.5 if season == "summer" else 0.8
    peak_hours = range(7, 19)  # 7AM-7PM

    date_range = pd.date_range(start=start_date, end=end_date, freq=f"{interval_min}T")
    df = pd.DataFrame({"timestamp": date_range})

    df["usage_kwh"] = np.abs(np.random.normal(
        loc=5*season_multiplier,
        scale=2*season_multiplier,
        size=len(df)
    )).round(3)

    spike_indices = random.sample(range(len(df)), int(len(df)*0.05))
    df.loc[spike_indices, "usage_kwh"] *= 5

    df["kva"] = np.random.uniform(10, 100, len(df)).round(3)
    df.loc[df.sample(frac=missing_prob).index, "kva"] = np.nan

    df["quality"] = "A"
    df.loc[df.sample(frac=missing_prob/2).index, "quality"] = None

    df["condition"] = df["timestamp"].dt.hour.apply(
        lambda h: "Peak" if h in peak_hours else "Off-Peak"
    )

    if pd.to_datetime(start_date).year % 4 == 0:
        df.loc[df["timestamp"].dt.date == datetime(2024, 2, 29).date(), "usage_kwh"] = 0

    # Rename columns to match column_map
    df.rename(columns={
        "usage_kwh": column_map["usage"],
        "kva": column_map["kva"],
        "quality": column_map["quality"],
        "condition": column_map["condition"],
        "timestamp": column_map["timestamp"]
    }, inplace=True)

    return df.reset_index(drop=True)

# Dummy rates and constants
PEAK_RATE = 0.30
OFFPEAK_RATE = 0.20
LOSS_FACTOR = 1.1

LREC_RATE = 0.05
VEEC_RATE = 0.02
SREC_RATE = 0.03

AEMO_MARKET_RATE = 0.01
AEMO_ANCILLARY_RATE = 0.005
AEMO_DAILY_RATE = 0.50

METER_CHARGE_ANNUAL = 100
DAYS_IN_YEAR = 365
METER_CHARGE_DAILY = METER_CHARGE_ANNUAL / DAYS_IN_YEAR

LLVT2_PEAK_ENERGY_RATE = 0.28
LLVT2_OFFPEAK_ENERGY_RATE = 0.18
LLVT2_PEAK_DEMAND_RATE = 10.00
LLVT2_SUMMER_INCENTIVE_RATE = 8.00

def add_tariff_columns(df: pd.DataFrame) -> pd.DataFrame:
    df["Retail_Peak"] = df.apply(
        lambda row: row[column_map["usage"]] * PEAK_RATE * LOSS_FACTOR if row[column_map["condition"]] == "Peak" else 0, axis=1)

    df["Retail_OffPeak"] = df.apply(
        lambda row: row[column_map["usage"]] * OFFPEAK_RATE * LOSS_FACTOR if row[column_map["condition"]] == "Off-Peak" else 0, axis=1)

    df["Total_Usage"] = df[column_map["usage"]]

    df["LRECs"] = df["Total_Usage"] * LREC_RATE * LOSS_FACTOR
    df["VEECs"] = df["Total_Usage"] * VEEC_RATE * LOSS_FACTOR
    df["SRECs"] = df["Total_Usage"] * SREC_RATE * LOSS_FACTOR

    df["AEMO_Market_Fee_Daily"] = AEMO_DAILY_RATE
    df["AEMO_Market_Fee"] = df["Total_Usage"] * AEMO_MARKET_RATE * LOSS_FACTOR
    df["AEMO_Ancillary_Fee_UFE"] = df["Total_Usage"] * AEMO_ANCILLARY_RATE * LOSS_FACTOR

    df["Meter_Charge"] = METER_CHARGE_DAILY

    df["LLVT2_Peak_Energy_Total"] = df.apply(
        lambda row: row[column_map["usage"]] * LLVT2_PEAK_ENERGY_RATE if row[column_map["condition"]] == "Peak" else 0, axis=1)

    df["LLVT2_Off_Peak_Energy"] = df.apply(
        lambda row: row[column_map["usage"]] * LLVT2_OFFPEAK_ENERGY_RATE if row[column_map["condition"]] == "Off-Peak" else 0, axis=1)

    DAY_COUNT = 31
    df["LLVT2_Peak_Demand"] = df[column_map["kva"]] * LLVT2_PEAK_DEMAND_RATE / DAY_COUNT
    df["LLVT2_Summer_Incentive_Demand"] = df[column_map["kva"]] * LLVT2_SUMMER_INCENTIVE_RATE / DAY_COUNT

    return df

def prompt_for_inputs():
    print("=== Energy Data Generator ===")
    start_date = input("Enter start date (YYYY-MM-DD) [2024-01-01]: ") or "2024-01-01"
    end_date = input("Enter end date (YYYY-MM-DD) [2024-12-31]: ") or "2024-12-31"
    try:
        interval_min = int(input("Enter interval in minutes [30]: ") or "30")
    except ValueError:
        interval_min = 30
    try:
        missing_prob = float(input("Enter missing value probability (0-1) [0.07]: ") or "0.07")
    except ValueError:
        missing_prob = 0.07
    season = input("Enter season (summer/winter) [summer]: ") or "summer"
    return start_date, end_date, interval_min, missing_prob, season

if __name__ == "__main__":
    start_date, end_date, interval_min, missing_prob, season = prompt_for_inputs()
    df = generate_usage_data(
        start_date=start_date,
        end_date=end_date,
        interval_min=interval_min,
        missing_prob=missing_prob,
        season=season
    )
    df = add_tariff_columns(df)
    df.to_csv("dummy_energy_tariff_data.csv", index=False)
    print("Successfully created 'dummy_energy_tariff_data.csv'.")
    # Uncomment below to also populate the database
    # init_database()