import os
import sys
import pytest
import pandas as pd
from datetime import date

# Make src importable
THIS_DIR = os.path.dirname(__file__)                 # .../current/src/api/tests
SRC_DIR = os.path.abspath(os.path.join(THIS_DIR, "..", ".."))  # .../current/src
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from system import EnergyBillingSystem
from utils.safe_eval import UnsafeExpression

# --------------------------
# Stub API data
# --------------------------
CUSTOMER_ID = 1
STUB_CUSTOMER = {"id": CUSTOMER_ID, "name": "Test Customer"}
STUB_REGION = {"region_id": 1, "region_name": "TestRegion", "summer_months": "[6,7,8]", "loss_factor": 1.05}
STUB_UNIT_DEFS = [
    # Only physical units here
    {"unit": "kWh", "factor": 1.0, "conversion_type": "static", "factor_function": None},
]
STUB_FORMULAS = [
    {"charge_type": "energy", "expression": "total_usage * rate * loss_factor"}
]
STUB_TARIFF_COMPONENTS = [
    # Use "kWh" 
    {"id": 1, "category_name": "Energy Charge", "unit_type": "energy", "rate_per_unit": 0.5, "unit": "kWh", "loss_factor": 1.05}
]
STUB_USAGE = [
    {"timestamp": "2025-08-01T01:00:00", "usage_kwh": 10, "kva": 5},
    {"timestamp": "2025-08-01T17:00:00", "usage_kwh": 20, "kva": 10},
    {"timestamp": "2025-08-02T18:00:00", "usage_kwh": 30, "kva": 15},
]

# --------------------------
# Integration test
# --------------------------
def test_energy_billing_system_integration(monkeypatch):
    system = EnergyBillingSystem(customer_id=CUSTOMER_ID)

    # Mock requests.get
    def mock_get(url, params=None):
        class MockResponse:
            def json(self_inner):
                if "customers" in url:
                    return [STUB_CUSTOMER]
                if "regions" in url:
                    return STUB_REGION
                if "unit_definitions" in url:
                    return STUB_UNIT_DEFS
                if "formulas" in url:
                    return STUB_FORMULAS
                if "tariff_components" in url:
                    return STUB_TARIFF_COMPONENTS
                if "meter_readings" in url:
                    return STUB_USAGE
                return {}
        return MockResponse()
    monkeypatch.setattr("requests.get", mock_get)

    # Mock user input for network peak/off-peak
    monkeypatch.setattr("builtins.input", lambda prompt: "")

    # Load config
    system.load_config()

    # Convert usage data to DataFrame and add 'ReadingDateTime'
    df = pd.DataFrame(STUB_USAGE)
    df['ReadingDateTime'] = pd.to_datetime(df['timestamp'])

    # Compute charges
    start_date = date(2025, 8, 1)
    end_date = date(2025, 8, 2)
    charges = system.calculate_charges(df, start_date, end_date)

    # Expected calculation:
    # total_usage = 10 + 20 + 30 = 60
    # rate = 0.5
    # loss_factor = 1.05
    expected = round(60 * 0.5 * 1.05, 2)

    assert "Energy Charge" in charges
    assert charges["Energy Charge"] == expected

    # Test unsafe formula is blocked
    system.formulas["energy"] = "__import__('os').system('echo unsafe')"
    charges = system.calculate_charges(df, start_date, end_date)
    # It should NOT calculate anything for Energy Charge
    assert "Energy Charge" not in charges or charges["Energy Charge"] == 0


# --------------------------
# Test save_invoice
# --------------------------
def test_save_invoice(monkeypatch):
    system = EnergyBillingSystem(customer_id=CUSTOMER_ID)
    system.plan = {"components": STUB_TARIFF_COMPONENTS}

    charges = {"Energy Charge": 31.5}
    start_date = date(2025, 8, 1)
    end_date = date(2025, 8, 2)

    # Mock requests.post
    called = {}
    def mock_post(url, json):
        called["payload"] = json
        class Resp:
            status_code = 200
            text = "OK"
        return Resp()
    monkeypatch.setattr("requests.post", mock_post)

    system.save_invoice(charges, start_date, end_date)
    assert called["payload"]["total_cost"] == sum(charges.values())
    assert called["payload"]["breakdowns"][0]["component_id"] == 1
