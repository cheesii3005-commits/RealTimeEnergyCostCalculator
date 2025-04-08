import pandas as pd
import sqlalchemy
import logging
from datetime import datetime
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
            '$/kVA/month': 1.0,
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

    # fuzzy matching for other bills?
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
        """Calculate charge for usage-based components"""
        tariff = self.tariffs[component]
        rate = self._convert_units(tariff['Rate'], tariff['Unit'])
        return usage * rate * tariff.get('LossFactor', 1.0)

    def _calculate_fixed_charge(self, days: int, component: str) -> float:
        """Calculate fixed duration-based charges"""
        tariff = self.tariffs[component]
        rate = self._convert_units(tariff['Rate'], tariff['Unit'])
        return rate * days

    # making invoice
    def process_invoice(self, data_path: str) -> Dict:
        """Main processing pipeline"""
        try:
            df = pd.read_excel(data_path)
            df['ReadingDateTime'] = pd.to_datetime(df['ReadingDateTime'], 
                                                 format='%d/%m/%Y %H:%M:%S')
            
            if df['Quality'].isin(['A']).sum() != len(df):
                logging.warning("Data quality issues detected")

            charges = {}
            
            # retail 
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

            # environment
            total_usage = df['E (Usage kWh)'].sum()
            for env_component in ['LRECs', 'VEECs', 'SRECs']:
                charges[env_component] = self._calculate_usage_charge(total_usage, env_component)

            # market
            days = (df['ReadingDateTime'].max() - df['ReadingDateTime'].min()).days + 1
            charges['AEMO_Market_Fee'] = self._calculate_fixed_charge(days, 'AEMO_Market_Fee_Daily')
            
            # meter (fixed)
            charges['Meter_Charge'] = self._convert_units(
                self.tariffs['Meter_Charge']['Rate'],
                self.tariffs['Meter_Charge']['Unit']
            ) * days

            # network (if applicable)
            if 'network_peak_hours' in self.config:
                network_peak_usage = self._calculate_network_charges(df)
                charges.update(network_peak_usage)

            return charges

        except Exception as e:
            logging.error(f"Processing failed: {str(e)}")
            raise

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
                invoice_df = pd.DataFrame([charges])  # Convert dictionary to DataFrame
                invoice_df.to_csv(self.config['output_path'], index=False)  # Save to CSV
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
            
        return charges

if __name__ == "__main__":
    billing_system = EnergyBillingSystem(config_path="../docs/config.yaml")
    charges = billing_system.process_invoice("../data/Sample Meter Data.xlsx")
    billing_system.save_results(charges)
    # billing_system.save_results(charges, db_conn="postgresql://user:pass@localhost/db")