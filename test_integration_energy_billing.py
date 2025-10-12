# tests/test_integration_energy_billing.py

#- End-to-end coverage: fetches data from API, runs billing system, validates invoice
#- Safe formula evaluation via utils/safe_eval.py
#- Logs all variables and charge calculations
#- Optional POST to API

#1. Install requirements: pip install pytest requests pandas
#2. Start FastAPI server: uvicorn main:app --reload
#3. Run integration tests: pytest -q tests/test_integration_energy_billing.py

#- Fetches data from API and calculates charges with safe_eval.
#- Checks invoice output and logs all variables for auditing.
#- Make sure at least one customer exists in API for tests to pass.


from datetime import date
import pytest
import requests
import sys
import os

# Add project root to sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from system import EnergyBillingSystem
from utils.safe_eval import safe_eval, UnsafeExpression


# Configuration

API_URL = "http://127.0.0.1:8000"
TEST_START_DATE = date(2024, 1, 1)
TEST_END_DATE = date(2024, 1, 31)


# Helper Functions

def get_first_customer_id():
    """Fetch the first customer ID from the API."""
    resp = requests.get(f"{API_URL}/customers")
    resp.raise_for_status()
    customers = resp.json()
    if not customers:
        raise ValueError("No customers available in API to run integration test.")
    return customers[0]["id"]


# API Availability Test

def test_api_availability():
    # Ensure API is running and accessible.
    resp = requests.get(f"{API_URL}/regions")
    assert resp.status_code == 200, "FastAPI server not responding properly"


# Safe Eval Security Test

def test_safe_eval_security():
    # Verify that safe_eval correctly blocks unsafe code.
    # Allowed expressions
    assert safe_eval("2 + 3 * 4", {}) == 14
    assert safe_eval("max(1, 5)", {}) == 5
    assert safe_eval("3 if 1 < 2 else 4", {}) == 3

    # Forbidden expressions
    forbidden_expressions = [
        "__import__('os').system('rm -rf /')",
        "[x for x in range(5)]",
        "lambda x: x",
        "(1).__class__",
        "f'{1+2}'",
    ]
    for expr in forbidden_expressions:
        with pytest.raises(UnsafeExpression):
            safe_eval(expr, {})

# End-to-End Integration Test

def test_energy_billing_integration(monkeypatch):
    # End-to-end test: fetches data, runs billing system, validates invoice output.
    # Patch input() to avoid blocking during CI / automated tests
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    customer_id = get_first_customer_id()
    billing = EnergyBillingSystem(customer_id=customer_id)

    # Calculate charges
    invoice = billing.calculate_from_api(
        api_url=API_URL,
        start_date=TEST_START_DATE,
        end_date=TEST_END_DATE,
    )

    # Validate invoice structure
    assert isinstance(invoice, dict), "Invoice result should be a dictionary"
    assert len(invoice) > 0, "Invoice must have at least one charge component"

    # Validate numeric values
    for k, v in invoice.items():
        assert isinstance(v, (int, float)), f"Invoice value for {k} not numeric"
        assert v >= 0, f"Negative charge detected for {k}"

    # Print invoice breakdown for demo
    print("\n--- Invoice Breakdown ---")
    for k, v in invoice.items():
        print(f"{k:20s}: ${v:.2f}")
    print(f"{'TOTAL':20s}: ${sum(invoice.values()):.2f}")


# Optional: Invoice POST Test

def test_invoice_post_to_api(monkeypatch):
    # Optionally test invoice creation endpoint.
    # Patch input() to avoid blocking
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    customer_id = get_first_customer_id()
    billing = EnergyBillingSystem(customer_id=customer_id)

    invoice = billing.calculate_from_api(
        api_url=API_URL,
        start_date=TEST_START_DATE,
        end_date=TEST_END_DATE,
    )

    payload = {
        "customer_id": customer_id,
        "period_start": str(TEST_START_DATE),
        "period_end": str(TEST_END_DATE),
        "total_cost": sum(invoice.values()),
        "breakdowns": [
            {"component_id": idx + 1, "units_used": 1.0, "cost": float(v)}
            for idx, (k, v) in enumerate(invoice.items())
        ],
    }

    response = requests.post(f"{API_URL}/invoices", json=payload)
    assert response.status_code in (200, 201), f"Invoice POST failed: {response.text}"
    print("\nInvoice successfully posted to API.")
