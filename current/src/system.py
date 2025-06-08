"""
Energy Billing System
This script calculates energy charges based on usage data and tariff information.
It includes functionalities for loading configuration, processing invoices, and saving results.
Integrates with a database for storing tariff plans, units, and formulas.
Required files: usage data (Excel), tariff data (CSV), and configuration (YAML).

Modified date: 2025-06-7
Version: 3.0 (API Integration)
"""
import pandas as pd
import yaml
import calendar
import logging
import argparse
import requests
from datetime import date, datetime
from typing import Dict

logging.basicConfig(
    filename='../docs/energy_billing.log', 
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

BASE_URL = "http://localhost:8000"
PEAK_HOURS = range(17, 22)  # hardcoded as not in DB

class EnergyBillingSystem:
    def __init__(self, customer_id: int):
        self.customer_id = customer_id
        self.plan = None
        self.region = None
        self.unit_defs = {}
        self.formulas = {}

    def load_config(self):
        # Get customer
        customer = requests.get(f"{BASE_URL}/customers").json()
        customer = next(c for c in customer if c['id'] == self.customer_id)

        # Get region from DB
        self.region = requests.get(f"{BASE_URL}/regions/1").json()

        # YAML CONFIG - Placeholder, unsure how these should be fetched
        with open("../docs/config.yaml", "r") as f:
            config = yaml.safe_load(f)

        # Merge YAML region data (like summer_months, loss_factor, etc.)
        yaml_region_data = config.get("regions", {}).get(self.region['region_name'])
        if yaml_region_data:
            self.region.update(yaml_region_data)

        # Load formulas
        self.formulas = config.get("charge_formulas", {})

        # Load unit definitions
        self.unit_defs = config.get("unit_definitions", {})

        # Get tariff components
        self.plan = {"id": 0}
        self.plan["components"] = requests.get(
            f"{BASE_URL}/tariff_components",
            params={"region_id": self.region["region_id"]}
        ).json()

        # Load formulas
        self.formulas = config.get("charge_formulas", {})

        # Load unit definitions
        self.unit_defs = config.get("unit_definitions", {})

    def _is_leap_year(self, y: int):
        return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)

    def _convert_units(self, value: float, unit: str, start_date: date, end_date: date) -> float:
        logging.info(f"Converting units: {unit}")
        converted = float(value)
        unit_parts = unit.split('/')
        days_in_range = (end_date - start_date).days + 1  # inclusive
        
        for part in unit_parts:
            part = part.strip()
            defn = self.unit_defs.get(part)
            logging.info(f"Conversion: {converted} * {defn['factor']} (type: {defn['conversion_type']})")


            if not defn:
                raise ValueError(f"Undefined unit: {part}")
            
            logging.info(f"Conversion: {converted} * {defn['factor']} (type: {defn['conversion_type']})")

            if defn['conversion_type'] == 'static':
                converted *= defn['factor']
            elif defn['conversion_type'] == 'dynamic':
                if defn['factor_function'] == 'days_in_month':
                    days_in_period = (end_date - start_date).days + 1
                    days_in_month = calendar.monthrange(start_date.year, start_date.month)[1]
                    converted *= (days_in_period / days_in_month)
                elif defn['factor_function'] == 'days_in_year':
                    days_in_year = 366 if self._is_leap_year(start_date.year) else 365
                    converted *= (days_in_range / days_in_year)
                    
        return converted

    def fetch_usage_data(self, start: date, end: date) -> pd.DataFrame:
        res = requests.get(f"{BASE_URL}/meter_readings", params={
            "customer_id": self.customer_id,
            "start": str(start),
            "end": str(end)
        })
        df = pd.DataFrame(res.json())
        if df.empty:
            raise ValueError("No usage data in given period")
        df['ReadingDateTime'] = pd.to_datetime(df['timestamp'])
        return df

    def _get_peak_usage(self, df: pd.DataFrame) -> float:
        return df[df['ReadingDateTime'].dt.hour.isin(PEAK_HOURS)]['usage_kwh'].sum()

    def calculate_charges(self, df: pd.DataFrame, start: date, end: date) -> Dict[str, float]:
        # calculate total usage and max demand
        print("== COMPONENTS IN PLAN ==")
        for comp in self.plan['components']:
            print(f"{comp['category_name']} ({comp['unit_type']}) - {comp['id']}")
        print("== END COMPONENTS IN PLAN ==")
        
        total_usage = df['usage_kwh'].sum()
        max_kva = df['kva'].max() if 'kva' in df.columns else 0
        days = (end - start).days + 1
        charges = {}

        for comp in self.plan['components']:
            # skip seasonal components if not applicable
            if "summer" in comp['category_name'].lower() and start.month not in self.region['summer_months']:
                continue
            
            # convert rate
            rate = self._convert_units(comp['rate_per_unit'], comp['unit'], start, end)
            variables = {
                'total_usage': total_usage,
                'peak_usage': self._get_peak_usage(df),
                'off_peak_usage': total_usage - self._get_peak_usage(df),
                'max_kva': max_kva,
                'rate': rate,
                'loss_factor': comp['loss_factor'] or self.region['loss_factor'],
                'days': days
            }
            # calculate charge
            charge_type = comp['unit_type']
            formula = self.formulas.get(charge_type.lower())
            if not formula:
                continue
            try:
                charges[comp['category_name']] = round(eval(formula, {}, variables), 2)
            except Exception as e:
                logging.warning(f"Error in {comp['category_name']}: {e}")

        return charges

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--customer_id', required=True, type=int) # 1 EXISTS IN DB
    parser.add_argument('--start', required=True) # YYYY-MM-DD
    parser.add_argument('--end', required=True) # YYYY-MM-DD
    args = parser.parse_args()

    billing = EnergyBillingSystem(args.customer_id)
    billing.load_config()
    start_date, end_date = date.fromisoformat(args.start), date.fromisoformat(args.end)
    df = billing.fetch_usage_data(start_date, end_date)
    charges = billing.calculate_charges(df, start_date, end_date)

    print(f"\nCharges for customer {args.customer_id}, from {start_date} to {end_date}:") # TODO: ADD TO INVOICE TABLE USING ENDPOINT (AFTER CONFIRMING VALIDITY)
    for k, v in charges.items():
        print(f"  {k}: ${v:.2f}")
    print(f"Total: ${sum(charges.values()):.2f}")

    # POST INVOICE
    # Build breakdowns payload
    breakdowns_payload = []
    for comp in billing.plan['components']:
        name = comp['category_name']
        if name in charges:
            breakdowns_payload.append({
                "component_id": comp['id'],
                "units_used": 1,  # Placeholder, unsure how these should be fetched
                "cost": charges[name]
            })

    invoice_payload = {
        "customer_id": args.customer_id,
        "period_start": args.start,
        "period_end": args.end,
        "total_cost": round(sum(charges.values()), 2),
        "breakdowns": breakdowns_payload
    }

    # Send to API
    res = requests.post(f"{BASE_URL}/invoices", json=invoice_payload)
    if res.status_code == 200:
        print(f"✅ Invoice created. ID: {res.json()['invoice_id']}")
    else:
        print(f"❌ Failed to create invoice: {res.status_code} - {res.text}")
        
if __name__ == "__main__":
    main()

# must use by cli example: python system.py --customer_id 1 --start 2023-09-01 --end 2023-10-01
