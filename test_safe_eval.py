# tests/test_safe_eval.py
import os, sys, math, pytest

# make 'current/src' importable
THIS_DIR = os.path.dirname(__file__)  # .../current/src/api/tests
PROJECT_SRC = os.path.abspath(os.path.join(THIS_DIR, "..", ".."))  # .../current/src
if PROJECT_SRC not in sys.path:
    sys.path.insert(0, PROJECT_SRC)

from utils.safe_eval import safe_eval, DEFAULT_FUNCTIONS, UnsafeExpression

def test_basic_arithmetic():
    v = {"total_usage": 150, "rate": 0.25}
    assert safe_eval("total_usage * rate", v) == 37.5
    assert safe_eval("(total_usage - 100) * rate", v) == 12.5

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

def test_disallow_unknown_name():
    with pytest.raises(UnsafeExpression):
        safe_eval("unknown + 1", {})

def test_disallow_non_whitelisted_function():
    with pytest.raises(UnsafeExpression):
        safe_eval("sum([1,2,3])", {})

def test_disallow_attribute_access():
    with pytest.raises(UnsafeExpression):
        safe_eval("().__class__", {})

def test_disallow_subscript():
    with pytest.raises(UnsafeExpression):
        safe_eval("rate[0]", {"rate": 1})

def test_disallow_comprehension():
    with pytest.raises(UnsafeExpression):
        safe_eval("[x for x in (1,2,3)]", {})

def test_disallow_lambda():
    with pytest.raises(UnsafeExpression):
        safe_eval("(lambda: 1)()", {})

def test_disallow_dunder_names():
    with pytest.raises(UnsafeExpression):
        safe_eval("__import__('os')", {})

def test_no_eval_escape_via_min_dunder_call():
    with pytest.raises(UnsafeExpression):
        safe_eval("min.__call__(1,2)", {})

def test_pow_bounded():
    v = {"x": 10}
    with pytest.raises(UnsafeExpression):
        safe_eval("x ** 100", v)

def test_number_too_large():
    with pytest.raises(UnsafeExpression):
        safe_eval("10**20", {})

def test_zero_division_propagates():
    with pytest.raises(ZeroDivisionError):
        safe_eval("1/0", {})

def test_keyword_args_round():
    v = {"x": 3.14159}
    assert safe_eval("round(x, 2)", v) == round(3.14159, 2)  