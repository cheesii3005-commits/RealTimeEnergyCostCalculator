"""
Energy Billing System
This script calculates energy charges based on usage data and tariff information.
It includes functionalities for loading configuration, processing invoices, and saving results.
Required files: usage data (Excel), tariff data (CSV), and configuration (YAML).

Modified date: 2025-04-13
Version: 1.1
"""

import argparse
from datetime import datetime, date
import pandas as pd
import sqlalchemy
import logging
from typing import Dict, Optional

# logging config for debugging
logging.basicConfig(filename='../docs/energy_billing.log', level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

class EnergyBillingSystem:
    def __init__(self, config_path: str = "config.yaml"):
        self.config = self._load_config(config_path)
        self.tariffs = self._load_tariffs()
        self.conversion_factors = {
            'c/kWh': 0.01,
            '$/kWh': 1.0,
            '$/kVA/Mth': 1.0/31, # monthly to daily conversion
            'c/day': 0.01,
            '$/meter/year': 1.0/365 # flexible unit appending feature?
        }
        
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
        """Load and validate tariff data"""
        tariffs = pd.read_csv(self.config['tariff_path'])
        required_columns = ['Component', 'Rate', 'Unit', 'LossFactor', 'ChargeType']
        if not all(col in tariffs.columns for col in required_columns):
            raise ValueError("Missing required columns in tariff file")
            
        return tariffs.set_index('Component').to_dict(orient='index')

    # should make tariff csv unit part more direct
    # or hierarchical parsing for units
    # like "c/kWh" -> "c" and "kWh"
    def _convert_units(self, value: float, unit: str) -> float:
        """Handle unit conversions"""
        if unit not in self.conversion_factors:
            raise ValueError(f"Unknown unit: {unit}")
        return value * self.conversion_factors[unit]

    # component charge categorisation is crucial here
    # consider developing rule-based engine
    def _calculate_usage_charge(self, usage: float, component: str) -> float:
        """Calculate charge for usage-based components with robust handling for missing LossFactor."""
        tariff = self.tariffs[component]
        rate = self._convert_units(tariff['Rate'], tariff['Unit'])
        # Ensure LossFactor defaults to 1.0 if it is missing or NaN
        loss_factor = tariff.get('LossFactor', 1.0)
        if pd.isna(loss_factor):  # Check for NaN
            loss_factor = 1.0
        return usage * rate * loss_factor


    def _calculate_fixed_charge(self, days: int, component: str) -> float:
        """Calculate fixed duration-based charges"""
        tariff = self.tariffs[component]
        rate = self._convert_units(tariff['Rate'], tariff['Unit'])
        return rate * days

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

    def _calculate_network_charges(self, df: pd.DataFrame) -> Dict:
        """Calculate network-specific charges"""
        network_config = self.config.get('network_charges', {})
        charges = {}
        
        if 'peak_hours' in network_config:
            peak_hours = network_config['peak_hours']
            peak_condition = df['ReadingDateTime'].dt.hour.isin(peak_hours)
            peak_usage = df[peak_condition]['E (Usage kWh)'].sum()
            charges['Network_Peak'] = self._calculate_usage_charge(
                peak_usage, 
                network_config['peak_component']
            )
            max_kva = df[df['Condition'] == "Peak"]['KVA'].max()
            charges['LLVT2_Peak_Demand'] = max_kva * self.tariffs['Rate'] / 31

        return charges

    def process_invoice(self, data_path: str, target_date: Optional[date] = None) -> Dict:
        """Main processing pipeline with optional date filtering"""
        try:
            df = pd.read_excel(data_path)
            df['ReadingDateTime'] = pd.to_datetime(df['ReadingDateTime'], 
                                                 format='%d/%m/%Y %H:%M:%S')
            
            # filter data for the target date if specified
            if target_date:
                df = df[df['ReadingDateTime'].dt.date == target_date]
                if df.empty:
                    raise ValueError(f"No data found for date: {target_date}")
            
            # existing validation and processing logic (can be refactored)
            if df['Quality'].isin(['A']).sum() != len(df):
                logging.warning("Data quality issues detected")

            charges = {}
            total_usage = df['E (Usage kWh)'].sum()

            # Retail charges
            peak_condition = (df['ReadingDateTime'].dt.weekday < 5) & \
                            (df['ReadingDateTime'].dt.hour.between(
                                self.config['retail_peak_start'], 
                                self.config['retail_peak_end']))
            
            peak_usage = df[peak_condition]['E (Usage kWh)'].sum()
            off_peak_usage = df[~peak_condition]['E (Usage kWh)'].sum()
            
            charges.update({
                'Retail_Peak': self._calculate_usage_charge(peak_usage, 'VIC_Peak'),
                'Retail_OffPeak': self._calculate_usage_charge(off_peak_usage, 'VIC_Off_Peak')
            })

            # Environment charges
            for env_component in ['LRECs', 'VEECs', 'SRECs']:
                charges[env_component] = self._calculate_usage_charge(total_usage, env_component)

            # Market charges
            charges.update({
                'AEMO_Market_Fee_Daily': self._calculate_usage_charge(total_usage, 'AEMO_Market_Fee_Daily'),
                'AEMO_Ancillary_Fee_UFE': self._calculate_usage_charge(total_usage, 'AEMO_Ancillary_Fee_UFE'),
                'AEMO_Market_Fee_30_Days': self._calculate_fixed_charge(1, 'AEMO_Market_Fee_30_Days'),
            })
            
            # Meter charges
            charges['Meter_Charge'] = self._convert_units(
                self.tariffs['Meter_Charge']['Rate'],
                self.tariffs['Meter_Charge']['Unit']
            )

            # Network charges
            if 'network_peak_hours' in self.config:
                peak_condition = df['ReadingDateTime'].dt.hour.isin(
                    self.config['network_peak_hours'])
                network_peak_usage = df[peak_condition]['E (Usage kWh)'].sum()
                network_off_peak_usage = total_usage - network_peak_usage
                print(f"Network Peak Usage: {network_peak_usage} kWh")
                print(f"Network Off-Peak Usage: {network_off_peak_usage} kWh")

            max_kva = df[peak_condition]['KVA'].max()
                
            charges.update({                   # usage param should be updated if network peak hours differ
                'LLVT2_Peak_Energy': self._calculate_usage_charge(peak_usage, 'LLVT2_Peak_Energy'), 
                'LLVT2_Off_Peak_Energy': self._calculate_usage_charge(off_peak_usage, 'LLVT2_Off_Peak_Energy'),
                'LLVT2_Peak_Demand': self._convert_units(
                    self.tariffs['LLVT2_Peak_Demand']['Rate'],
                    self.tariffs['LLVT2_Peak_Demand']['Unit']
                ) * max_kva,
                'LLVT2_Summer_Incentive_Demand': self._convert_units(
                    self.tariffs['LLVT2_Summer_Incentive_Demand']['Rate'],
                    self.tariffs['LLVT2_Summer_Incentive_Demand']['Unit']
                ) * max_kva
            })
            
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
    
    # Print results
    total = sum(charges.values())
    print(f"\nDaily Charges Breakdown for {target_date}:")
    for component, amount in charges.items():
        print(f"  {component}: ${amount:.2f}")
    print(f"Total: ${total:.2f}\n")
    
    billing_system.save_results(charges)