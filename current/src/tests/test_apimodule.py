import pytest
from core.system_api_module import process_period


@pytest.fixture
def period_inputs():
    return {
        "nmi": "TESTNMI123",
        "start": "2025-01-01",
        "end": "2025-01-02",
        "tariff": "T1"
    }


def test_process_period(period_inputs):
    result = process_period(**period_inputs)

    # Context checks
    context = result["context_json"]
    assert context["nmi"] == "TESTNMI123"
    assert context["tariff"] == "T1"
    assert context["period_start"] == "2025-01-01"
    assert context["period_end"] == "2025-01-02"
    assert context["intervals"] == 49 

    # Result checks
    result = result["result_json"]
    assert pytest.approx(result["total_usage_kwh"], rel=1e-6) == 49.0
    assert result["max_kw_demand"] == 2.0
    assert result["incentive_kva"] == 2.2
    assert set(result["bands_breakdown"].keys()).issubset({"Off-Peak", "Shoulder", "Peak"})
    assert sum(result["bands_breakdown"].values()) == 49
