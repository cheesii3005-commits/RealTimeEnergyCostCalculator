import calendar
from datetime import date
from models import Session, TariffPlan, UnitDefinition, Formula

def convert_units(value: float, unit: str, start_date: date, end_date: date, unit_defs: dict) -> float:
    """Convert rates based on unit definitions (static/dynamic)."""
    converted = float(value)
    unit_parts = unit.split('/')
    days_in_range = (end_date - start_date).days + 1

    for part in unit_parts:
        part = part.strip()
        defn = unit_defs.get(part)
        if not defn:
            raise ValueError(f"Undefined unit: {part}")

        if defn.conversion_type == 'static':
            converted *= defn.factor
        elif defn.conversion_type == 'dynamic':
            if defn.factor_function == 'days_in_month':
                days_in_month = calendar.monthrange(start_date.year, start_date.month)[1]
                converted *= (days_in_range / days_in_month)
            elif defn.factor_function == 'days_in_year':
                is_leap = start_date.year % 4 == 0 and (start_date.year % 100 != 0 or start_date.year % 400 == 0)
                days_in_year = 366 if is_leap else 365
                converted *= (days_in_range / days_in_year)
        else:
            raise ValueError(f"Unknown conversion type: {defn.conversion_type}")

    return converted

def main():
    session = Session()
    plan = session.query(TariffPlan).filter_by(name="Shell Tariff Plan").first()
    if not plan:
        print("Error: 'Shell Tariff Plan' not found. Ensure the database is initialized.")
        return

    unit_defs = {u.unit: u for u in session.query(UnitDefinition).all()}
    formulas = {f.charge_type: f.expression for f in session.query(Formula).all()}

    # Collect user inputs
    start_date = date.fromisoformat(input("Start Date (YYYY-MM-DD): "))
    end_date = date.fromisoformat(input("End Date (YYYY-MM-DD): "))
    total_usage = float(input("Total Usage (kWh): "))
    retail_peak = float(input("Retail Peak Usage (kWh): "))
    network_peak = float(input("Network Peak Usage (kWh): "))
    max_kva = float(input("Max Peak KVA: "))
    days_in_range = (end_date - start_date).days + 1
    retail_off_peak = total_usage - retail_peak
    network_off_peak = total_usage - network_peak

    charges = {}
    for component in plan.tariff_components:
        try:
            # Convert rate and handle loss factor
            converted_rate = convert_units(component.rate, component.unit, start_date, end_date, unit_defs)
            loss_factor = component.loss_factor if component.loss_factor else plan.region.loss_factor
            formula = formulas[component.charge_type]
        except Exception as e:
            print(f"Skipping {component.name} due to error: {e}")
            continue

        # Determine variables based on charge type
        variables = {}
        if component.charge_type == 'usage_peak':
            variables = {'peak_usage': retail_peak, 'rate': converted_rate, 'loss_factor': loss_factor}
        elif component.charge_type == 'usage_offpeak':
            variables = {'off_peak_usage': retail_off_peak, 'rate': converted_rate, 'loss_factor': loss_factor}
        elif component.charge_type == 'network_peak':
            variables = {'peak_usage': network_peak, 'rate': converted_rate, 'loss_factor': loss_factor}
        elif component.charge_type == 'network_offpeak':
            variables = {'off_peak_usage': network_off_peak, 'rate': converted_rate, 'loss_factor': loss_factor}
        elif component.charge_type == 'usage_total':
            variables = {'total_usage': total_usage, 'rate': converted_rate, 'loss_factor': loss_factor}
        elif component.charge_type == 'fixed':
            variables = {'rate': converted_rate, 'days': days_in_range}
        elif component.charge_type == 'demand':
            variables = {'max_kva': max_kva, 'rate': converted_rate}
        elif component.charge_type == 'environment':
            variables = {'total_usage': total_usage, 'rate': converted_rate, 'loss_factor': loss_factor}
        else:
            print(f"Unsupported charge type: {component.charge_type}")
            continue

        # Calculate charge
        try:
            charge = eval(formula, {}, variables)
            charges[component.name] = round(charge, 2)
        except Exception as e:
            print(f"Error calculating {component.name}: {e}")
            charges[component.name] = 0.0

    # Display results
    print("\n--- Invoice Breakdown ---")
    total = 0.0
    for name, amt in charges.items():
        print(f"{name}: ${amt:.2f}")
        total += amt
    print(f"\nTotal: ${total:.2f}")

if __name__ == "__main__":
    main()