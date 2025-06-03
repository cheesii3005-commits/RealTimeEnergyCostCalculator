from system import EnergyBillingSystem
from datetime import date

billing = EnergyBillingSystem()
invoice = billing.calculate_from_api(
    api_url="http://localhost:8000",
    customer_id=1,
    start_date=date(2024, 1, 1),
    end_date=date(2024, 1, 31)
)
print(invoice)