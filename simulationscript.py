#This simulation script:
# works entirely through API endpoints
#PostgreSQL backend
#mimics real world usage like seeding, processing, veryfying invoices

import requests
from datetime import date

BASE_URL = "http://127.0.0.1:8000"

def api_get(endpoint, params=None):
    response = requests.get(f"{BASE_URL}{endpoint}", params=params)
    print(f"[GET] {endpoint} -> {response.status_code}")
    return response.json()

def api_post(endpoint, payload):
    response = requests.post(f"{BASE_URL}{endpoint}", json=payload)
    print(f"[POST] {endpoint} -> {response.status_code}")
    return response.json()

def run_simulation():
    print("\n Running full API-based simulation...\n")

    # 1. Get an existing customer
    customers = api_get("/customers")
    if not customers:
        print(" No customers found. Seed at least 1 customer via DB or admin panel.")
        return
    customer = customers[0]
    customer_id = customer["id"]
    print(f" Found customer: {customer['company_name']} (ID: {customer_id})")

    # 2. Fetch meter readings
    readings = api_get("/meter_readings", params={"customer_id": customer_id})
    if not readings:
        print(" No meter readings available for this customer.")
        return
    total_usage = sum(r["usage_kwh"] for r in readings)
    print(f" Retrieved {len(readings)} readings — Total usage: {total_usage:.2f} kWh")

    # 3. Fetch tariff components based on customer's region
    region_id = customer["region_id"]
    components = api_get("/tariff_components", params={"region_id": region_id})
    if not components:
        print(" No tariff components found for this region.")
        return
    component = components[0]
    rate = component["rate_per_unit"]
    total_cost = round(total_usage * rate, 4)
    print(f" Using component {component['id']} — Rate: {rate:.4f}, Total cost: {total_cost:.2f}")

    # 4. Submit invoice creation
    payload = {
        "customer_id": customer_id,
        "period_start": "2025-06-01",
        "period_end": "2025-06-10",
        "total_cost": total_cost,
        "breakdowns": [{
            "component_id": component["id"],
            "units_used": total_usage,
            "cost": total_cost
        }]
    }

    result = api_post("/invoices", payload)
    if "invoice_id" not in result:
        print(" Invoice creation failed:", result)
        return
    invoice_id = result["invoice_id"]
    print(f" Invoice created with ID: {invoice_id}")

    # 5. Confirm by fetching invoice
    invoices = api_get(f"/invoices/{customer_id}")
    print(f"\n Invoice list for customer {customer_id}:")
    for inv in invoices:
        print(f" - Invoice {inv['id']} | Period: {inv['period_start']} to {inv['period_end']} | Total: {inv['total_cost']}")

if __name__ == "__main__":
    run_simulation()