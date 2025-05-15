"""
Energy Billing System
This script calculates energy charges based on usage data and tariff information.
It includes functionalities for loading configuration, processing invoices, and saving results.
Integrates with a database for storing tariff plans, units, and formulas.
Required files: usage data (Excel), tariff data (CSV), and configuration (YAML).

Modified date: 2025-05-13
Version: 2.1
"""

import pandas as pd
from models import Session, Invoice, TariffPlan, UnitDefinition, Formula, Region, TariffComponent
from datetime import date, datetime
import calendar
import logging
from typing import Dict, List
import argparse

logging.basicConfig(
    filename='../docs/energy_billing.log', 
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class EnergyBillingSystem:
    def __init__(self):
        self.session = Session()
        self.unit_defs = {u.unit: u for u in self.session.query(UnitDefinition).all()}
        self.formulas = {f.charge_type: f.expression for f in self.session.query(Formula).all()}
        self.plan = None
        self.region = None

    def load_plan(self, plan_name: str):
        self.plan = self.session.query(TariffPlan).filter(TariffPlan.name.ilike(plan_name)).first()
        if not self.plan:
            raise ValueError(f"Tariff plan {plan_name} not found")
        self.region = self.plan.region
        logging.info(f"Loaded tariff components: {[component.name for component in self.plan.tariff_components]}")

    def _get_dynamic_factor(self, factor_function: str, target_date: date) -> float:
        if factor_function == 'days_in_month':
            return calendar.monthrange(target_date.year, target_date.month)[1]
        elif factor_function == 'days_in_year':
            return 366 if self._is_leap_year(target_date.year) else 365
        raise ValueError(f"Unknown factor function: {factor_function}")

    def _is_leap_year(self, year: int) -> bool:
        return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)

    def _convert_units(self, value: float, unit: str, start_date: date, end_date: date) -> float:
        logging.info(f"Converting units: {unit}")
        converted = float(value)
        unit_parts = unit.split('/')
        days_in_range = (end_date - start_date).days + 1  # inclusive
        
        for part in unit_parts:
            part = part.strip()
            defn = self.unit_defs.get(part)
            logging.info(f"Processing unit part: {part} (defn: {defn})")

            if not defn:
                raise ValueError(f"Undefined unit: {part}")
            
            logging.info(f"Conversion: {converted} * {defn.factor} (type: {defn.conversion_type})")
            
            if defn.conversion_type == 'static':
                converted *= defn.factor
            elif defn.conversion_type == 'dynamic':
                if defn.factor_function == 'days_in_month':
                    days_in_period = (end_date - start_date).days + 1
                    days_in_month = calendar.monthrange(start_date.year, start_date.month)[1]
                    converted *= (days_in_period / days_in_month)
                elif defn.factor_function == 'days_in_year':
                    days_in_year = 366 if self._is_leap_year(start_date.year) else 365
                    converted *= (days_in_range / days_in_year)
        return converted
    
    def calculate_charges(self, data_path: str, start_date: date, end_date: date) -> Dict[str, float]:
        logging.info(f"Starting charge calculation for {start_date} to {end_date}")
        
        # filter data
        try:
            df = pd.read_excel(data_path)
            df['ReadingDateTime'] = pd.to_datetime(df['ReadingDateTime'])
            mask = (df['ReadingDateTime'].dt.date >= start_date) & (df['ReadingDateTime'].dt.date <= end_date)
            df = df.loc[mask]
        except Exception as e:
            logging.error(f"Error loading or filtering data: {e}")
            raise

        if df.empty:
            logging.error(f"No data between {start_date} and {end_date}")
            raise ValueError(f"No data between {start_date} and {end_date}")
        
        logging.info(f"Filtered DataFrame: {df.head()}")

        # calculate total usage and max demand
        # TODO: Need to work on parsing for the columns
        total_usage = df['E (Usage kWh)'].sum()
        max_kva = df['KVA'].max() if 'KVA' in df.columns else 0
        days_in_range = (end_date - start_date).days + 1

        logging.info(f"Total usage: {total_usage}, Max kVA: {max_kva}, Days in range: {days_in_range}")

        charges = {}
        for component in self.plan.tariff_components:
            logging.info(f"Processing component: {component.name}")
            
            # skip seasonal components if not applicable
            if "summer" in component.name.lower() and start_date.month not in self.region.summer_months:
                logging.info(f"Skipping component {component.name} due to seasonal mismatch")
                continue
            
            # convert rate
            try:
                rate = self._convert_units(component.rate, component.unit, start_date, end_date)
                logging.info(f"Converted rate for {component.name}: {rate}")
            except Exception as e:
                logging.error(f"Error converting rate for {component.name}: {e}")
                continue
            
            # process charge type
            # loss factor might have missing values
            variables = {
                'total_usage': total_usage,
                'peak_usage': self._get_peak_usage(df, component),
                'off_peak_usage': total_usage - self._get_peak_usage(df, component),
                'max_kva': max_kva,
                'rate': rate,
                'loss_factor': component.loss_factor or self.region.loss_factor,
                'days': days_in_range
            }

            # debug
            debug_message = (
                f"Calculating {component.name}:\n"
                f"  Unit: {component.unit} => Determined usage type: {component.charge_type}\n"
                f"  Using formula: {self.formulas.get(component.charge_type.lower())}\n"
                f"  Evaluation variables: {variables}\n"
                f"  Tariff details: Rate = {component.rate} {component.unit}, Converted Rate = {rate}, Loss factor = {self.region.loss_factor}"
            )
            logging.info(debug_message)
            
            # calculate charge from formula
            formula = self.formulas.get(component.charge_type.lower())
            if not formula:
                logging.warning(f"No formula for {component.charge_type}")
                continue
            
            try:
                charge = eval(formula, {}, variables)
                charges[component.name] = round(charge, 2)
                logging.info(f"Charge for {component.name}: {charges[component.name]}")
            except Exception as e:
                logging.error(f"Error calculating charge for {component.name}: {e}")
        
        logging.info(f"Final charges: {charges}")
        return charges

    def _get_peak_usage(self, df: pd.DataFrame, component: TariffComponent) -> float:
        """Calculate peak usage based on component or region's peak hours."""
        if component.conditions and 'peak_hours' in component.conditions:
            peak_hours = component.conditions['peak_hours']
        else:
            # from the region
            peak_hours = range(self.region.retail_peak_start, self.region.retail_peak_end + 1)
        
        return df[df['ReadingDateTime'].dt.hour.isin(peak_hours)]['E (Usage kWh)'].sum()

    def save_invoice(self, charges: Dict, start_date: date, end_date: date):
        cleaned_charges = {k: (v if not pd.isna(v) else 0) for k, v in charges.items()}

        invoice = Invoice(
            calculation_date=datetime.now(),
            start_date=start_date,
            end_date=end_date,
            total_amount=sum(cleaned_charges.values()),
            details=cleaned_charges,
            plan=self.plan
        )
        self.session.add(invoice)
        self.session.commit()

def main():
    parser = argparse.ArgumentParser(description='Energy Billing Calculator')
    parser.add_argument('--start', required=True, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end', required=True, help='End date (YYYY-MM-DD)')
    parser.add_argument('--data', required=True, help='Meter data file path')
    parser.add_argument('--plan', required=True, help='Tariff plan name')
    
    args = parser.parse_args()
    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)
    
    try:
        billing = EnergyBillingSystem()
        billing.load_plan(args.plan)
        charges = billing.calculate_charges(args.data, start_date, end_date)
        billing.save_invoice(charges, start_date, end_date)
        
        print(f"\nInvoice for {start_date} to {end_date}:")
        for comp, amt in charges.items():
            print(f"  {comp}: ${amt:.2f}")
        print(f"Total: ${sum(charges.values()):.2f}")
    except Exception as e:
        logging.error(f"Fatal error: {str(e)}")
        print(f"Error: {e}")

if __name__ == "__main__":
    main()