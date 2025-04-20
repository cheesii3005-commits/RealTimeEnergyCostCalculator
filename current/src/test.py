"""
Energy Billing System
This script calculates energy charges based on usage data and tariff information.
It includes functionalities for loading configuration, processing invoices, and saving results.
Required files: usage data (Excel), tariff data (CSV), and configuration (YAML).

Modified date: 2025-04-20
Version: 1.2
"""

import argparse
from datetime import datetime, date
import pandas as pd
import sqlalchemy
import logging
from typing import Dict, Optional
import calendar
import math

# logging config for debugging
logging.basicConfig(filename='../docs/energy_billing.log', level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

class EnergyBillingSystem:
    def __init__(self, config_path: str = "config.yaml"):
        self.config = self._load_config(config_path)
        self.tariffs = self._load_tariffs()
        self.unit_definitions = self.config['unit_definitions']
        self.charge_formulas = self.config['charge_formulas']

    def _get_dynamic_factor(self, factor_function: str, target_date: date) -> float:
        if factor_function == 'days_in_month':
            return calendar.monthrange(target_date.year, target_date.month)[1]
        elif factor_function == 'days_in_year':
            return 366 if self._is_leap_year(target_date.year) else 365
        else:
            raise ValueError(f"Unknown factor function: {factor_function}")
        
    def _is_leap_year(self, year: int) -> bool:
        return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        
    # initial loading
    def _load_config(self, path: str) -> Dict:
        """Load configuration from YAML file"""
        try:
            import yaml
            with open(path) as f:
                return yaml.safe_load(f)
        except Exception as e:
            logging.error(f"Config load error: {str(e)}")
            raise

    # synonym matching for other bills?
    # terminology context needed
    # consider taxonomies, ontologies, and vocabularies
    def _load_tariffs(self) -> Dict:
        """Load and validate tariff data with NaN handling"""
        tariffs = pd.read_csv(self.config['tariff_path'])
        required_columns = ['Component', 'Rate', 'Unit', 'LossFactor', 'ChargeType']
        
        if not all(col in tariffs.columns for col in required_columns):
            raise ValueError("Missing required columns in tariff file")
        
        # Convert empty LossFactor to 1.0
        tariffs['LossFactor'] = tariffs['LossFactor'].fillna(1.0)
        
        return tariffs.set_index('Component').to_dict(orient='index')

    # should make tariff csv unit part more direct
    # or hierarchical parsing for units
    # like "c/kWh" -> "c" and "kWh"
    def _convert_units(self, value: float, unit: str, target_date: date) -> float:
        """Handle complex unit conversions with date awareness"""
        converted = float(value)
        unit_parts = unit.split('/')
        
        for part in unit_parts:
            part = part.strip()
            defn = self.unit_definitions.get(part, {})
            
            if defn.get('conversion_type') == 'static':
                converted *= defn['factor']
            elif defn.get('conversion_type') == 'dynamic':
                days = self._get_dynamic_factor(defn['factor_function'], target_date)
                converted /= days  
                
        return converted


    # Based on the clients feedback, they seem to want the users to be able to input additional data into the system
    # TODO: Modify the system to allow dynamic input of charges
    # Note: Summer incentive demand is calculated differently, only for summer months
    # TODO: Observe and validate determination of max kva from LLVT2 peak demand
    # Approach: Units does it all - with kWh and such will use the usages and where there isn't, use only the rates
    # Conclusion: All units should be used for conversion AND determination of formulas
    def _calculate_component_charge(self, component: str, variables: dict, target_date: date) -> float:
        tariff = self.tariffs[component]
        unit_str = tariff['Unit'].lower()  # Process unit string in lowercase for consistency

        # only calculate it during summer months.
        if "summer" in component.lower() and "incentive" in component.lower():
            summer_months = self.config.get("summer_months", [12, 1, 2])
            if target_date.month not in summer_months:
                logging.info(f"Skipping {component} as target date {target_date} is not in summer months: {summer_months}.")
                print(f"Skipping {component} as target date {target_date} is not in summer months: {summer_months}.")
                return 0.0

        if "kwh" in unit_str:
            # if unit contains kWh, use a usage-based calculation.
            usage_key = 'usage_total'  # default
            if "peak" in component.lower() and "off" not in component.lower():
                usage_key = 'usage_peak'
            elif ("off" in component.lower() or "off-peak" in component.lower()) and "peak" in component.lower():
                usage_key = 'usage_offpeak'
        elif "kva" in unit_str and ("mth" in unit_str or "month" in unit_str):
            usage_key = 'demand'
        elif "$/day" in unit_str or "meter/year" in unit_str:
            usage_key = 'fixed'
        elif "kwh" not in unit_str and "kva" not in unit_str:
            usage_key = 'fixed'
        else:
            usage_key = 'usage_total'

        # special handling: for network charges, force network formula.
        if "network" in component.lower():
            usage_key = 'network'

        # retrieve the formula based on the usage type.
        if tariff['ChargeType'].lower() == "fixed" and usage_key == 'fixed':
            formula = self.charge_formulas.get("fixed")
        else:
            formula = self.charge_formulas.get(usage_key)

        if formula is None:
            raise ValueError(f"No formula defined for usage type: {usage_key}")

        # convert rate using the unit conversion function.
        rate = self._convert_units(tariff['Rate'], tariff['Unit'], target_date)
        loss_factor = tariff.get('LossFactor', 1.0)

        eval_vars = {
            'peak_usage': variables.get('peak_usage', 0),
            'off_peak_usage': variables.get('off_peak_usage', 0),
            'total_usage': variables.get('total_usage', 0),
            'rate': rate,
            'loss_factor': loss_factor,
            'max_kva': variables.get('max_kva', 0),
            'days': variables.get('days', 1),
            'usage': variables.get('total_usage', 0)  # default generic usage is total_usage
        }

        debug_message = (
            f"Calculating {component}:\n"
            f"  Unit: {tariff['Unit']} => Determined usage type: {usage_key}\n"
            f"  Using formula: {formula}\n"
            f"  Evaluation variables: {eval_vars}\n"
            f"  Tariff details: Rate = {tariff['Rate']} {tariff['Unit']}, Converted Rate = {rate}, Loss factor = {loss_factor}"
        )
        logging.info(debug_message)
        print(debug_message)

        try:
            charge = eval(formula, {}, eval_vars)
        except Exception as e:
            logging.error(f"Failed to calculate {component}: {str(e)}")
            raise

        result_message = f"Result for {component}: {charge}"
        logging.info(result_message)
        print(result_message)

        return charge


    def save_results(self, charges: Dict, db_conn: Optional[str] = None):
        """Save results to database and/or CSV"""
        invoice_df = pd.DataFrame([charges])
        invoice_df.to_csv(self.config['output_path'], index=False)
        
        # postgresql connection
        # to be completed fully
        if db_conn and self.config.get('database'):
            engine = sqlalchemy.create_engine(db_conn)
            invoice_df.to_sql(
                self.config['database']['table'],
                engine,
                if_exists='append',
                index=False
            )
            logging.info(f"Data saved to {self.config['database']['table']}")
        elif self.config.get('output_path'):
            try:
                invoice_df = pd.DataFrame([charges])  # convert dictionary to DataFrame
                invoice_df.to_csv(self.config['output_path'], index=False)  
                logging.info(f"Results saved to {self.config['output_path']}")
            except Exception as e:
                logging.error(f"Error saving results to CSV: {str(e)}")
                raise


    def process_invoice(self, data_path: str, target_date: Optional[date] = None) -> Dict:
        """Main processing pipeline with optional date filtering"""
        try:
            df = pd.read_excel(data_path)
            df['ReadingDateTime'] = pd.to_datetime(df['ReadingDateTime'], format='%d/%m/%Y %H:%M:%S')
            
            if target_date:
                df = df[df['ReadingDateTime'].dt.date == target_date]
                if df.empty:
                    raise ValueError(f"No data found for date: {target_date}")
            
            if df['Quality'].isin(['A']).sum() != len(df):
                logging.warning("Data quality issues detected")

            total_usage = df['E (Usage kWh)'].sum()
            peak_condition = (df['ReadingDateTime'].dt.weekday < 5) & \
                            (df['ReadingDateTime'].dt.hour.between(
                                self.config['retail_peak_start'],
                                self.config['retail_peak_end']))
            peak_usage = df[peak_condition]['E (Usage kWh)'].sum()
            off_peak_usage = df[~peak_condition]['E (Usage kWh)'].sum()
            
            # For network demand, assume max demand is provided
            max_kva = df['Max Demand kVA'].max() if 'Max Demand kVA' in df.columns else 0
            
            variables = {
                'total_usage': total_usage,
                'peak_usage': peak_usage,
                'off_peak_usage': off_peak_usage,
                'max_kva': max_kva,
                'days': 1  # daily processing by default
            }
            
            # If network-specific filtering is needed
            if 'network_charges' in self.config:
                network_peak_condition = df['ReadingDateTime'].dt.hour.isin(
                    self.config['network_charges']['peak_hours']
                )
                variables['network_peak_usage'] = df[network_peak_condition]['E (Usage kWh)'].sum()
                variables['max_kva'] = df[network_peak_condition]['KVA'].max()

            charges = {}
            # Iterate through all tariffs (assume your component names are keys in the tariff dictionary)
            for component in self.tariffs:
                try:
                    charge = self._calculate_component_charge(component, variables.copy(), target_date)
                    charges[component] = charge
                except KeyError as e:
                    logging.warning(f"Skipping component {component}: {e}")
            return charges

        except Exception as e:
            logging.error(f"Processing failed: {str(e)}")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Calculate daily energy charges.')
    parser.add_argument('--date', type=str, required=True, 
                       help='Target date in YYYY-MM-DD format')
    args = parser.parse_args()
    
    try:
        target_date = datetime.strptime(args.date, '%Y-%m-%d').date()
    except ValueError:
        raise SystemExit("Invalid date format. Use YYYY-MM-DD.")

    billing_system = EnergyBillingSystem(config_path="../docs/config.yaml")
    charges = billing_system.process_invoice(
        "../data/Sample Meter Data.xlsx", 
        target_date=target_date
    )
    
    # results display
    total = sum(charges.values())
    print(f"\nDaily Charges Breakdown for {target_date}:")
    for component, amount in charges.items():
        print(f"  {component}: ${amount:.2f}")
    print(f"Total: ${total:.2f}\n")
    
    billing_system.save_results(charges)

"""
Last run:
chee7@chee7-Xunil:~/Swinburne/Sem5/COS40005/COS40005---Capstone-A/current/src$ python3 test.py --date 2023-08-01

Daily Charges Breakdown for 2023-08-01:
  VIC_Peak: $118.19
  VIC_Off_Peak: $82.75
  LRECs: $17.01
  VEECs: $24.35
  SRECs: $14.88
  LLVT2_Peak_Energy: $39.47
  LLVT2_Off_Peak_Energy: $27.99
  LLVT2_Peak_Demand: $361.14
  LLVT2_Summer_Incentive_Demand: $273.04
  AEMO_Market_Fee: $0.02
  AEMO_Ancillary_Fee_UFE: $0.00
  AEMO_Market_Fee_Daily: $0.00
  Meter_Charge: $6.58
Total: $965.40

# Note: Market fees and ancillary fees are not included in the total
# Note: Network charges were not divided by number of days
"""