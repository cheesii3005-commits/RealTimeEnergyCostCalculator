#seed.py
#Purpose:
    #This script is used to populate the initial data (seed data) into the Energy Cost Calculator database.
    #It helps set up default Regions, Providers, Tariff Plans, Unit Definitions, and Formulas so that the application can run demos and tests without requiring manual data entry.

#How it works:
    #1. Imports the database models and session from models.py.
    #2. Connects to the PostgreSQL database specified in models.py.
    #3. Creates a database session.
    #4. Inserts predefined seed data into tables if they are empty.
    #5. Commits the transaction and closes the session.

from sqlalchemy.exc import IntegrityError
from db_models import Base, Region, Provider, TariffPlan, TariffComponent, UnitDefinition, Formula
from database import engine, Session

def seed_data():
    session = Session()

    try:
        # Regions
        
        vic = Region(
            name="Victoria",
            retail_peak_start=15,
            retail_peak_end=21,
            network_peak_hours=[17, 18, 19, 20],
            loss_factor=1.05,
            summer_months=[12, 1, 2]
        )
        nsw = Region(
            name="New South Wales",
            retail_peak_start=14,
            retail_peak_end=20,
            network_peak_hours=[16, 17, 18, 19],
            loss_factor=1.07,
            summer_months=[11, 12, 1, 2, 3]
        )
        session.add_all([vic, nsw])
        session.flush()  # get IDs

        # Providers
        
        agl = Provider(name="AGL", region_id=vic.id)
        origin = Provider(name="Origin Energy", region_id=nsw.id)
        session.add_all([agl, origin])
        session.flush()

        # Tariff Plans
        
        agl_plan = TariffPlan(
            name="AGL Basic Saver",
            type="Residential",
            provider_id=agl.id,
            region_id=vic.id
        )
        origin_plan = TariffPlan(
            name="Origin Everyday",
            type="Residential",
            provider_id=origin.id,
            region_id=nsw.id
        )
        session.add_all([agl_plan, origin_plan])
        session.flush()

        # Tariff Components
       
        agl_components = [
            TariffComponent(
                name="Supply Charge",
                rate=0.95,
                charge_type="Daily",
                unit="day",
                tariff_plan_id=agl_plan.id
            ),
            TariffComponent(
                name="Usage Charge Peak",
                rate=0.32,
                charge_type="Energy",
                unit="kWh",
                tariff_plan_id=agl_plan.id
            )
        ]

        origin_components = [
            TariffComponent(
                name="Supply Charge",
                rate=1.02,
                charge_type="Daily",
                unit="day",
                tariff_plan_id=origin_plan.id
            ),
            TariffComponent(
                name="Usage Charge Anytime",
                rate=0.28,
                charge_type="Energy",
                unit="kWh",
                tariff_plan_id=origin_plan.id
            )
        ]

        session.add_all(agl_components + origin_components)

        # Unit Definitions
        
        units = [
            UnitDefinition(unit="kWh", conversion_type="energy", factor=1.0),
            UnitDefinition(unit="MWh", conversion_type="energy", factor=1000.0),
            UnitDefinition(unit="day", conversion_type="time", factor=1.0),
            UnitDefinition(unit="hour", conversion_type="time", factor=1.0/24.0),
        ]
        session.add_all(units)

        # Formulas
        
        formulas = [
            Formula(charge_type="Daily", expression="rate * days"),
            Formula(charge_type="Energy", expression="rate * kWh * loss_factor")
        ]
        session.add_all(formulas)

        # Commit everything
        session.commit()
        print("Database seeded successfully!")

    except IntegrityError as e:
        session.rollback()
        print(f"Integrity error (probably duplicate seed): {e}")
    except Exception as e:
        session.rollback()
        print(f"Error seeding database: {e}")
    finally:
        session.close()


if __name__ == "__main__":
    # Create tables if they don’t exist
    Base.metadata.create_all(bind=engine)
    seed_data() 