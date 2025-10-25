import pytest
from src.api.main import validate_calculation_ast
from src.core.safe_eval import ALLOWED_VAR_NAMES, DEFAULT_FUNCTIONS

def test_validate_known_allowed_names():
    # build expression using some of the real allowed names
    for var in ("max_kw", "max_kva", "total_usage", "rate"):
        if var in ALLOWED_VAR_NAMES:
            assert validate_calculation_ast(f"{var} * rate") is None
            
def test_validate_simple_allowed_expr():
    assert validate_calculation_ast("total_usage * rate") is None
    assert validate_calculation_ast("min(total_usage, 100) * rate") is None

def test_validate_forbidden_attribute_call():
    err = validate_calculation_ast("math.sin(total_usage)")
    assert err is not None  # attribute calls forbidden

def test_validate_unknown_name():
    err = validate_calculation_ast("total_use * rate")  # typo in name
    assert "unknown name" in err.lower()
