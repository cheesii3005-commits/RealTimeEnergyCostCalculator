
#Test for safe_eval
#1. Install requirements:  pip install pytest hypothesis requests pandas
#2. Run tests: pytest -q tests/test_safe_eval.py
   # or run all tests:
   #pytest -q tests/

#- Tests check allowed formulas, unsafe formulas, and random fuzzed inputs.

import os
import sys
import string
import pytest
from hypothesis import given, strategies as st, settings

# Ensure project src is in path
THIS_DIR = os.path.dirname(__file__)
PROJECT_SRC = os.path.abspath(os.path.join(THIS_DIR, "..", ".."))
if PROJECT_SRC not in sys.path:
    sys.path.insert(0, PROJECT_SRC)

from ..src.core.safe_eval import (
    safe_eval,
    DEFAULT_FUNCTIONS,
    UnsafeExpression,
    MAX_ABS_NUMBER,
    MAX_POW_EXPONENT,
    ALLOWED_VAR_NAMES,
)

# Allowed expressions

def test_allowed_var_names_contains_expected():
    for expected in ("total_usage", "peak_usage", "rate", "days", "max_kw"):
        assert expected in ALLOWED_VAR_NAMES, f"{expected} missing from ALLOWED_VAR_NAMES"

def test_basic_arithmetic():
    v = {"total_usage": 150, "rate": 0.25}
    assert safe_eval("total_usage * rate", v) == 37.5
    assert safe_eval("(total_usage - 100) * rate", v) == 12.5
    assert safe_eval("2 + 3 * 4", {}) == 14
    assert safe_eval("10 / 2 - 3", {}) == 2.0

def test_min_max_round():
    v = {"x": 3.7, "y": -2}
    assert safe_eval("min(x, 3)", v) == 3
    assert safe_eval("max(0, y)", v) == 0
    assert safe_eval("round(x)", v) == 4

def test_comparisons_and_ternary():
    v = {"a": 10, "b": 5}
    assert safe_eval("a > b", v) is True
    assert safe_eval("a if a > b else b", v) == 10
    assert safe_eval("1 if a <= b else 2", v) == 2

def test_math_functions_allowed():
    v = {"x": 9}
    assert safe_eval("sqrt(x)", v) == 3
    assert safe_eval("floor(3.9) + ceil(0.1)", v) == 4

def test_keyword_args_round():
    v = {"x": 3.14159}
    assert safe_eval("round(x, 2)", v) == round(3.14159, 2)

# Disallowed / Unsafe

@pytest.mark.parametrize(
    "expr",
    [
        "unknown + 1",
        "sum([1,2,3])",
        "().__class__",
        "rate[0]",
        "[x for x in (1,2,3)]",
        "(lambda: 1)()",
        "__import__('os')",
        "min.__call__(1,2)",
        "f'{1+2}'",
    ]
)
def test_disallowed_constructs(expr):
    with pytest.raises(UnsafeExpression):
        safe_eval(expr, {"x": 1}, DEFAULT_FUNCTIONS)

def test_pow_bounded_and_large_number():
    v = {"x": 10}
    with pytest.raises(UnsafeExpression):
        safe_eval("x ** 100", v)
    with pytest.raises(UnsafeExpression):
        safe_eval(f"2 ** {MAX_POW_EXPONENT + 1}", {})
    with pytest.raises(UnsafeExpression):
        safe_eval(str(MAX_ABS_NUMBER + 1), {})

def test_expression_depth_limit():
    deep = "1"
    for _ in range(1205):
        deep = f"({deep} + 1)"
    with pytest.raises(UnsafeExpression):
        safe_eval(deep, {})

def test_zero_division_propagates():
    with pytest.raises(ZeroDivisionError):
        safe_eval("1/0", {})

# Variable handling & whitelist enforcement

def test_variables_and_types():
    vars = {"a": 5, "b": 2}
    assert safe_eval("a + b", vars) == 7
    assert safe_eval("a * b", vars) == 10
    with pytest.raises(UnsafeExpression):
        safe_eval("c + 1", vars)

# Energy Billing System domain examples

SYSTEM_VARS = {
    "total_usage": 1000,
    "peak_usage": 400,
    "off_peak_usage": 600,
    "max_kva": 50,
    "incentive_kva": 50,
    "rate": 0.25,
    "loss_factor": 0.95,
    "days": 30,
}

def test_nested_arithmetic_domain():
    expr = "((((total_usage * 2) / 3) + 5) - 1) ** 2 + rate"
    result = safe_eval(expr, SYSTEM_VARS, DEFAULT_FUNCTIONS)
    assert isinstance(result, (int, float))

# Hypothesis-based fuzz extension

@settings(max_examples=200, deadline=None)
@given(
    expr=st.text(
        alphabet=string.ascii_letters + string.digits + " +-*/%()<>!=.,_",
        min_size=1,
        max_size=60,
    )
)
def test_hypothesis_fuzz(expr):
    try:
        safe_eval(expr, SYSTEM_VARS, DEFAULT_FUNCTIONS)
    except (UnsafeExpression, SyntaxError, ZeroDivisionError, TypeError, ValueError):
        pass
    except Exception as e:
        pytest.fail(f"Unexpected exception {e} for expr: {expr}")

@settings(max_examples=100)
@given(
    nums=st.lists(st.floats(-1000, 1000), min_size=2, max_size=5),
    ops=st.lists(st.sampled_from(["+", "-", "*", "/", "%", "**"]), min_size=1, max_size=4),
)
def test_structured_fuzz_numeric_expressions(nums, ops):
    expr_parts = []
    for i, num in enumerate(nums):
        expr_parts.append(str(num))
        if i < len(ops):
            expr_parts.append(ops[i])
    expr = " ".join(expr_parts)
    try:
        safe_eval(expr, {}, DEFAULT_FUNCTIONS)
    except (UnsafeExpression, SyntaxError, ZeroDivisionError, OverflowError):
        pass
    except Exception as e:
        pytest.fail(f"Unexpected exception {type(e).__name__} for expr: {expr}")
