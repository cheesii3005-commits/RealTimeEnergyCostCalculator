"""
Energy Billing System
This script calculates energy charges based on usage data and tariff information.
It includes functionalities for loading configuration, processing invoices, and saving results.
Required files: usage data (Excel), tariff data (CSV), and configuration (YAML).

Modified date: 2025-04-20
Version: 1.2
"""

import pandas as pd
from models import Session, Invoice
from models import TariffPlan, TariffComponent
from models import UnitDefinition, Formula
from datetime import date
import yaml
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import calendar
import logging

# Set up logging
logging.basicConfig(filename='../docs/energy_billing.log', level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')
class EnergyBillingSystem:
    def __init__(self, config_path: str = "config.yaml"):
        self.config = self._load_config(config_path)
        self.session = Session()
        self.unit_defs = self._load_unit_definitions()
        self.formulas = self._load_formulas()
        self.plan = None

    def _get_dynamic_factor(self, factor_function: str, target_date: date) -> float:
        if factor_function == 'days_in_month':
            return calendar.monthrange(target_date.year, target_date.month)[1]
        elif factor_function == 'days_in_year':
            return 366 if self._is_leap_year(target_date.year) else 365
        else:
            raise ValueError(f"Unknown factor function: {factor_function}")

    def _is_leap_year(self, year: int) -> bool:
        return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)

    def load_plan(self, plan_id):
        self.plan = self.session.query(TariffPlan).get(plan_id)
        if not self.plan:
            raise ValueError("Tariff plan not found")

    def calculate_charges(self, data_path: str, calc_date: date):
        df = pd.read_excel(data_path)
        df['ReadingDateTime'] = pd.to_datetime(df['ReadingDateTime'])
        
        # Date filtering
        df = df[df['ReadingDateTime'].dt.date == calc_date]
        if df.empty:
            raise ValueError(f"No data for {calc_date}")
        
        # Base metrics
        total_usage = df['E (Usage kWh)'].sum()
        max_kva = df['Max Demand kVA'].max() if 'Max Demand kVA' in df else 0
        region = self.plan.region
        
        # Time calculations
        days_in_month = calendar.monthrange(calc_date.year, calc_date.month)[1]
        
        charges = {}
        for component in self.plan.tariff_components:
            # Seasonal check
            if "summer" in component.name.lower():
                if calc_date.month not in self.config.get('summer_months', [12,1,2]):
                    continue
            
            # Unit conversion
            rate = self._convert_units(
                component.rate, 
                component.unit, 
                calc_date
            )
            
            # Variable preparation
            variables = {
                'peak_usage': self._get_peak_usage(df, component),
                'off_peak_usage': total_usage - self._get_peak_usage(df, component),
                'total_usage': total_usage,
                'max_kva': max_kva,
                'rate': rate,
                'loss_factor': region.loss_factor,
                'days': days_in_month if 'Mth' in component.unit else 1
            }
            
            try:
                charge = eval(self.formulas[component.charge_type], {}, variables)
                charges[component.name] = round(charge, 2)
            except KeyError:
                logging.error(f"No formula for {component.charge_type}")

        return charges

    def _get_peak_usage(self, df, component):
        peak_hours = component.conditions.get('peak_hours') or self.plan.region.peak_hours
        return df[df['ReadingDateTime'].dt.hour.isin(peak_hours)]['E (Usage kWh)'].sum()

    def save_invoice(self, charges, calc_date):
        invoice = Invoice(
            calculation_date=calc_date,
            total_amount=sum(charges.values()),
            details=charges,
            plan=self.plan
        )
        self.session.add(invoice)
        self.session.commit()
        return invoice

if __name__ == "__main__":
    from cli_handler import get_user_input
    
    # Get user input
    inputs = get_user_input()
    
    # Initialize system
    billing = EnergyBillingSystem()
    billing.load_plan(inputs['plan_id'])
    
    # Calculate and save
    charges = billing.calculate_charges(inputs['data_path'], inputs['calc_date'])
    invoice = billing.save_invoice(charges, inputs['calc_date'])
    
    # Display results
    print(f"\nInvoice #{invoice.id} ({inputs['calc_date']})")
    for comp, amt in charges.items():
        print(f"- {comp}: ${amt:.2f}")
    print(f"Total: ${sum(charges.values()):.2f}")
