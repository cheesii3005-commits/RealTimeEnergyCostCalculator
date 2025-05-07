from datetime import datetime
from models import Session, TariffPlan, Provider

def get_user_input():
    session = Session()
    
    # Date Range
    start_date = datetime.strptime(
        input("Start Date (YYYY-MM-DD): ").strip(), 
        "%Y-%m-%d"
    ).date()
    end_date = datetime.strptime(
        input("End Date (YYYY-MM-DD): ").strip(), 
        "%Y-%m-%d"
    ).date()
    
    # Provider and Plan Selection
    providers = session.query(Provider).all()
    print("\nProviders:")
    for i, p in enumerate(providers, 1):
        print(f"{i}. {p.name}")
    provider_idx = int(input("Select provider: ")) - 1
    provider = providers[provider_idx]
    
    plans = session.query(TariffPlan).filter_by(provider_id=provider.id).all()
    print("\nTariff Plans:")
    for i, p in enumerate(plans, 1):
        print(f"{i}. {p.name}")
    plan_idx = int(input("Select plan: ")) - 1
    plan = plans[plan_idx]
    
    return {
        'start_date': start_date,
        'end_date': end_date,
        'data_path': input("Meter data file path: ").strip(),
        'plan_name': plan.name
    }