import pytest
import os
import sys
THIS_DIR = os.path.dirname(__file__)
PROJECT_ROOT = os.path.abspath(os.path.join(THIS_DIR, ".."))

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from src.core.services.calc import _evaluate_expression
from math import isclose
from typing import Dict, Any, Optional, Tuple

def test_evaluate_ok():
    vars = {"total_usage": 100.0, "rate": 0.2, "days": 1}
    val, err = _evaluate_expression("total_usage * rate", vars, comp_id="test_comp")
    assert err is None
    assert pytest.approx(val, rel=1e-6) == 20.0

def test_evaluate_unsafe():
    val, err = _evaluate_expression("__import__('os').system('ls')", {}, comp_id="bad")
    assert val == 0.0
    assert err is not None
    assert "dunder" in err.get("error", "") or "forbidden" in err.get("error", "")

def test_division_by_zero():
    val, err = _evaluate_expression("rate / (days - days)", {"rate": 1.0, "days": 1}, comp_id="div0")
    assert err is not None

def test_function_call_disallowed():
    val, err = _evaluate_expression("max(1,2)", {}, comp_id="call")
    assert val == 0.0
    assert err is not None
    assert "forbidden" in err.get("error", "") or "dunder" in err.get("error", "")

def test_attribute_access_disallowed():
    val, err = _evaluate_expression("().__class__", {}, comp_id="attr")
    assert val == 0.0
    assert err is not None
    assert "forbidden" in err.get("error", "") or "dunder" in err.get("error", "")

def test_allowed_arithmetic():
    val, err = _evaluate_expression("total_usage * rate", {"total_usage": 50, "rate": 0.2}, comp_id="ok")
    assert err is None
    assert pytest.approx(val, rel=1e-6) == 10.0