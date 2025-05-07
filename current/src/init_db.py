import os
import yaml
from glob import glob
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Session, Region, Provider, TariffPlan, TariffComponent, UnitDefinition, Formula

def load_configs(session):
    # Load all YAML files from /config
    config_dir = "../config"
    for yaml_file in glob(f"{config_dir}/*.yaml"):
        with open(yaml_file) as f:
            config = yaml.safe_load(f)
            # Store units
            for unit, defn in config.get('unit_definitions', {}).items():
                if not session.query(UnitDefinition).filter_by(unit=unit).first():
                    session.add(UnitDefinition(
                        unit=unit,
                        conversion_type=defn['conversion_type'],
                        factor=defn.get('factor', 1.0),
                        factor_function=defn.get('factor_function')
                    ))
            # Store formulas
            for charge_type, expr in config.get('charge_formulas', {}).items():
                if not session.query(Formula).filter_by(charge_type=charge_type).first():
                    session.add(Formula(
                        charge_type=charge_type,
                        expression=expr
                    ))
    session.commit()

def load_tariffs(session):
    # Load all CSVs from /tariffs
    tariff_dir = "../tariffs"
    for csv_file in glob(f"{tariff_dir}/*.csv"):
        provider_name = os.path.basename(csv_file).split('_')[0]  # "Shell_tariff.csv" → "Shell"
        provider = session.query(Provider).filter_by(name=provider_name).first()
        if not provider:
            provider = Provider(name=provider_name, type="RETAILER")
            session.add(provider)
        
        plan_name = os.path.splitext(os.path.basename(csv_file))[0]
        plan = TariffPlan(name=plan_name, provider=provider, region=session.query(Region).first())
        session.add(plan)
        
        df = pd.read_csv(csv_file)
        for _, row in df.iterrows():
            component = TariffComponent(
                name=row['Component'],
                rate=row['Rate'],
                unit=row['Unit'],
                charge_type=row['ChargeType'],
                plan=plan
            )
            session.add(component)
    session.commit()

if __name__ == "__main__":
    session = Session()
    load_configs(session)
    load_tariffs(session)