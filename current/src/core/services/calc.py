"""
Core calculation engine for tariff billing.

This module evaluates a canonical tariff JSON for a billing period, computes
usage aggregates, performs unit conversions, evaluates each component's
calculation expression safely, and returns a detailed breakdown and total cost.

It supports the canonical schema defined in docs/tariff_schema.json, including
the following:
  * Time bands and date ranges to assign peak/offpeak/shoulder labels
  * Components with units like c/kWh, c/day, $/kVA/Mth, $/meter/year
  * Multi-tier rate schedules (selects the applicable tier based on usage)
  * Seasonal applicability via the "season" property
  * Loss factors per component (default 1.0 if absent)
  * Safe evaluation of arithmetic expressions using allowed variables and
    whitelisted math functions (no eval or unsafe code)

Usage variables available for expressions:
  - total_usage: total kWh in period
  - peak_usage: kWh labelled "peak" by time bands
  - off_peak_usage: kWh not in peak (or as specified by offpeak bands)
  - shoulder_usage: kWh labelled "shoulder" (if defined)
  - max_kva: maximum kva recorded (if available, else 0)
  - incentive_kva: rolling or incentive demand (if available, else 0)
  - rate: dollar amount per unit (converted from published unit)
  - loss_factor: multiplier (defaults to 1.0 if absent)
  - days: integer number of days in billing period
  - billing_period_start, billing_period_end: strings YYYY-MM-DD

The engine persists a summary in calc_runs table via upsert_calc_run.
"""
from core.safe_eval import safe_eval as safe_eval_core, UnsafeExpression as UnsafeExpr
from decimal import Decimal
import numbers
from datetime import datetime, date, timezone, timedelta
import math
import ast
import calendar
import logging
from typing import Dict, Any, Optional, Callable, Tuple

from sqlalchemy import select, and_
from sqlalchemy.orm import Session

from ..models import TariffVersion, MeterReading, CalcRun
from .timeband import assign_band

# Set up logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('calc_debug.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def _to_number(val):
    """Convert Decimal or SQLAlchemy numeric to float, or return numeric as-is.
       Raises ValueError if non-numeric (defense-in-depth)."""
    if val is None:
        return 0.0
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, numbers.Number) and not isinstance(val, bool):
        return float(val)
    # attempt safe cast
    try:
        return float(val)
    except Exception:
        raise ValueError(f"Non-numeric value passed to evaluator: {type(val).__name__}")

def _build_expr_variables(base_vars: dict) -> dict:
    """
    Build the final variables dict passed to safe_eval.
    Adds common aliases (usage_peak, usage_peak etc) so tariff authors may use either name.
    Ensures all values are plain floats (safe_eval expects numeric primitives).
    """
    v_clean = {}
    # canonical names we expose
    allowed_keys = [
        "total_usage", "peak_usage", "off_peak_usage", "shoulder_usage",
        "max_kva", "incentive_kva", "rate", "loss_factor", "days",
        "billing_period_start", "billing_period_end"
    ]

    # include any usage_{band} keys from base_vars as-is (e.g. usage_peak, usage_offpeak)
    for k, val in base_vars.items():
        # convert decimals/numerics
        try:
            v_clean[k] = _to_number(val) if (k not in ("billing_period_start", "billing_period_end")) else val
        except Exception:
            # fallback: set to 0.0 and continue, but log
            logger.warning("Non-numeric variable %s=%s; coercing to 0.0", k, val)
            v_clean[k] = 0.0

    # Provide canonical alias names both forms so expressions are forgiving:
    # e.g. 'usage_peak' and 'peak_usage' both present; 'off_peak_usage' and 'offpeak' variants too.
    aliases = {
        "usage_total": "total_usage",
        "usage_peak": "peak_usage",
        "usage_offpeak": "off_peak_usage",
        "usage_off_peak": "off_peak_usage",
        "usage_shoulder": "shoulder_usage",
        "shoulder_usage": "shoulder_usage",
        "network_peak": "network_peak_usage",
        "network_offpeak": "network_off_peak_usage",
        "network_off_peak": "network_off_peak_usage",
    }
    for alias, target in aliases.items():
        # only create alias if target exists in v_clean
        if target in v_clean and alias not in v_clean:
            v_clean[alias] = v_clean[target]

    # also ensure short names (peak/offpeak) exist:
    if "peak_usage" in v_clean and "peak" not in v_clean:
        v_clean["peak"] = v_clean["peak_usage"]
    if "off_peak_usage" in v_clean and "offpeak" not in v_clean:
        v_clean["offpeak"] = v_clean["off_peak_usage"]
    if "shoulder_usage" in v_clean and "shoulder" not in v_clean:
        v_clean["shoulder"] = v_clean["shoulder_usage"]

    return v_clean

def _evaluate_expression(expr: str, variables: Dict[str, Any], comp_id: str = "") -> Tuple[float, Dict[str, str] or None]:
    """
    Evaluate expression using core.safe_eval but perform extra AST checks:
      - reject any function calls
      - reject any dunder names (names starting with __)
    Returns (float_value, None) on success, or (0.0, {"error": msg}) on failure.
    """
    expr = expr or ""
    # Quick parse to validate syntax and inspect AST for forbidden constructs
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        return 0.0, {"error": f"syntax error: {e}"}

    # Disallow any function calls
    class _CallChecker(ast.NodeVisitor):
        def visit_Call(self, node: ast.Call):
            raise ValueError("function calls are forbidden")

    # Disallow dunder names
    class _DunderChecker(ast.NodeVisitor):
        def visit_Name(self, node: ast.Name):
            if node.id.startswith("__"):
                raise ValueError("dunder names are forbidden")

    try:
        _CallChecker().visit(tree)
        _DunderChecker().visit(tree)
    except ValueError as e:
        raw_msg = str(e) or ""
        msg = raw_msg if ("dunder" in raw_msg.lower() or "forbidden" in raw_msg.lower()) else "forbidden: " + raw_msg
        logger.warning("Unsafe expression in comp_id=%s expr=%s -> %s", comp_id, expr, msg)
        return 0.0, {"error": msg}

    # Delegate to the existing safe evaluator and normalize its errors
    try:
        result = safe_eval_core(expr, variables or {})
        return float(result), None
    except UnsafeExpr as e:
        raw_msg = str(e) or ""
        expr_lower = expr.lower()
        # Prefer explicit 'dunder' message when expression contains __ or import attempts
        if "__" in expr or "__import__" in expr_lower or "import " in expr_lower:
            msg = "dunder names are forbidden"
        elif "dunder" in raw_msg.lower() or "forbidden" in raw_msg.lower():
            msg = raw_msg
        else:
            msg = "forbidden: " + raw_msg
        logger.warning("Unsafe expression in comp_id=%s expr=%s -> %s", comp_id, expr, msg)
        return 0.0, {"error": msg}
    except Exception as e:
        logger.exception("Error evaluating expression comp_id=%s expr=%s", comp_id, expr)
        return 0.0, {"error": str(e)}


# this function has been archived, currently using core.safe_eval; kept for reference
# def old_safe_eval(expr: str, variables: Dict[str, Any]) -> float:
#     """Safely evaluate an arithmetic expression using whitelisted functions.

#     Only allows basic arithmetic operations, comparison, boolean operators,
#     names corresponding to variables in `variables`, and functions from math,
#     min, max, and round.

#     Archived in favor of core.safe_eval; kept for reference.
#     Changed name to old_safe_eval for clarity.
#     """
#     # Prepare allowed names
#     allowed_funcs: Dict[str, Callable] = {
#         'min': min,
#         'max': max,
#         'round': round,
#     }
#     # Add math functions
#     for fname in dir(math):
#         if not fname.startswith('_'):
#             func = getattr(math, fname)
#             if callable(func):
#                 allowed_funcs[fname] = func

#     allowed_names = set(variables.keys()) | set(allowed_funcs.keys()) | {'math'}

#     def _eval(node):
#         if isinstance(node, ast.Expression):
#             return _eval(node.body)
#         if isinstance(node, ast.Num):  # type: ignore
#             return node.n
#         if isinstance(node, ast.Constant):  # for Python3.8+
#             return node.value
#         if isinstance(node, ast.BinOp):
#             left = _eval(node.left)
#             right = _eval(node.right)
#             if isinstance(node.op, ast.Add):
#                 return left + right
#             elif isinstance(node.op, ast.Sub):
#                 return left - right
#             elif isinstance(node.op, ast.Mult):
#                 return left * right
#             elif isinstance(node.op, ast.Div):
#                 return left / right
#             elif isinstance(node.op, ast.Mod):
#                 return left % right
#             elif isinstance(node.op, ast.Pow):
#                 return left ** right
#         if isinstance(node, ast.UnaryOp):
#             operand = _eval(node.operand)
#             if isinstance(node.op, ast.UAdd):
#                 return +operand
#             elif isinstance(node.op, ast.USub):
#                 return -operand
#         if isinstance(node, ast.Name):
#             if node.id in variables:
#                 return variables[node.id]
#             if node.id in allowed_funcs:
#                 return allowed_funcs[node.id]
#             if node.id == 'math':
#                 return math
#             raise ValueError(f"Use of name {node.id} not allowed")
#         if isinstance(node, ast.Call):
#             func = _eval(node.func)
#             args = [_eval(arg) for arg in node.args]
#             kwargs = {kw.arg: _eval(kw.value) for kw in node.keywords}
#             return func(*args, **kwargs)
#         if isinstance(node, ast.IfExp):
#             cond = _eval(node.test)
#             return _eval(node.body) if cond else _eval(node.orelse)
#         if isinstance(node, ast.Compare):
#             left = _eval(node.left)
#             results = []
#             for op, comparator in zip(node.ops, node.comparators):
#                 right = _eval(comparator)
#                 if isinstance(op, ast.Lt):
#                     results.append(left < right)
#                 elif isinstance(op, ast.LtE):
#                     results.append(left <= right)
#                 elif isinstance(op, ast.Gt):
#                     results.append(left > right)
#                 elif isinstance(op, ast.GtE):
#                     results.append(left >= right)
#                 elif isinstance(op, ast.Eq):
#                     results.append(left == right)
#                 elif isinstance(op, ast.NotEq):
#                     results.append(left != right)
#                 else:
#                     raise ValueError(f"Comparison operator {op} not allowed")
#                 left = right
#             return all(results)
#         if isinstance(node, ast.BoolOp):
#             values = [_eval(v) for v in node.values]
#             if isinstance(node.op, ast.And):
#                 return all(values)
#             elif isinstance(node.op, ast.Or):
#                 return any(values)
#         raise ValueError(f"Unsupported expression: {ast.dump(node)}")

#     try:
#         parsed = ast.parse(expr, mode='eval')
#     except Exception as e:
#         raise ValueError(f"Invalid expression: {expr}: {e}")
#     return float(_eval(parsed))


def _parse_rate(unit: str, value: float, days: int, billing_start: date) -> float:
    """
    Convert a published rate into a dollar value per unit for the billing period.

    For units expressed in cents (c/...), divide by 100 to convert to dollars.
    Prorate monthly or yearly rates based on the length of the billing period.

    Args:
        unit: original unit string from tariff (e.g. 'c/kWh', 'c/day', '$/kVA/Mth', '$/meter/year')
        value: numeric value from rate_schedule
        days: number of days in the billing period
        billing_start: start date of billing period (for month-based proration)

    Returns:
        Converted rate value in dollars per unit (prorated where appropriate).
    """
    if unit is None:
        return value
    unit = unit.strip().lower()
    rate = float(value)
    # Convert cents to dollars
    if unit.startswith('c/'):
        rate = rate / 100.0
        unit = unit[2:]
    # Handle per day charges
    if unit.endswith('/day'):
        # Already in $/day; the caller should multiply by days for total
        return rate
    # Per-kWh charges: rate already $/kWh
    if unit.endswith('/kwh'):
        return rate
    # Per-month or per-mth charges (e.g. $/kva/mth, $/kva/month, $/meter/month)
    if unit.endswith('/mth') or unit.endswith('/month'):
        # Determine the number of days in the billing month for proration
        month_days = calendar.monthrange(billing_start.year, billing_start.month)[1]
        return rate * (days / month_days)
    # Per-kva/month is handled above by the generic month logic
    # Per-year charges (e.g. $/meter/year)
    if unit.endswith('/meter/year') or unit.endswith('/year'):
        return rate * (days / 365.0)
    # Unknown unit: return the value as a dollar rate
    return rate


def _select_rate_value(rate_schedule: list, usage: float) -> float:
    """
    Select a value from a rate_schedule based on usage for tiered rates.

    If multiple tiers are defined with 'from' and/or 'to', choose the tier where
    usage is within the (from, to) bounds. If usage exceeds all defined tiers,
    use the last tier's value. If no tiers match, return the first value.
    """
    if not rate_schedule:
        return 0.0
    # If only one tier, return its value
    if len(rate_schedule) == 1:
        return float(rate_schedule[0].get('value', 0.0))
    # Find tier where usage is between from and to
    applicable = None
    for tier in rate_schedule:
        frm = tier.get('from')
        to = tier.get('to')
        val = float(tier.get('value', 0.0))
        if frm is None and (to is None or usage <= to):
            applicable = val
            break
        if frm is not None and to is None and usage >= frm:
            applicable = val
            break
        if frm is not None and to is not None and usage >= frm and usage < to:
            applicable = val
            break
    if applicable is not None:
        return applicable
    # Default to last tier's value
    return float(rate_schedule[-1].get('value', 0.0))


def calculate_bill(db: Session, customer_id: int, tariff_version_id: int, start: datetime, end: datetime):
    """
    Calculate a bill for a customer using the specified tariff version within
    a billing period. Returns a dict with total cost, a breakdown per component,
    and the units of currency.
    """
    tv = db.get(TariffVersion, tariff_version_id)
    if not tv:
        return {"total_cost": 0.0, "breakdown": {}, "units": "AUD"}
    canonical = tv.canonical_json or {}
    components = canonical.get("components", [])
    time_bands = canonical.get("time_bands", [])

    # The database stores timestamps in Melbourne time (no timezone info)
    # So we just need to remove the timezone info from the input timestamps
    if start.tzinfo is not None:
        start_utc = start.replace(tzinfo=None)
        logger.info(f"Removed timezone from start: {start} -> {start_utc}")
    else:
        start_utc = start
        
    if end.tzinfo is not None:
        end_utc = end.replace(tzinfo=None)
        logger.info(f"Removed timezone from end: {end} -> {end_utc}")
    else:
        end_utc = end

    # Fetch meter readings for the period
    readings = db.execute(
        select(MeterReading).where(
            MeterReading.customer_id == customer_id,
            MeterReading.timestamp >= start_utc,
            MeterReading.timestamp < end_utc
        ).order_by(MeterReading.timestamp.asc())
    ).scalars().all()

    # Compute days in period (inclusive of start date but not end date)
    # changes: added 1 for inclusive counting of days
    days = max(1, (end.date() - start.date()).days + 1)

    # Aggregate usage (kWh) by band and track kVA demand
    total_usage: float = 0.0
    peak_usage: float = 0.0
    off_peak_usage: float = 0.0
    shoulder_usage: float = 0.0
    max_kva: float = 0.0
    incentive_kva: float = 0.0
    
    # Debug: Track processed readings
    processed_count = 0
    
    logger.info(f"Starting calculation for customer {customer_id}, tariff {tariff_version_id}")
    logger.info(f"Period: {start} to {end}")
    logger.info(f"Found {len(readings)} meter readings from database")
    
    for r in readings:
        total_usage += float(r.kwh_used)
        processed_count += 1
        
        # Track kVA demand if available
        if r.kva_demand is not None:
            kva_value = float(r.kva_demand)
            max_kva = max(max_kva, kva_value)
            # For incentive kVA, we'll use the same value for now
            # In a real system, this might be calculated differently
            incentive_kva = max(incentive_kva, kva_value)
        
        # Determine which time band this reading falls into
        band_id = assign_band(r.timestamp, canonical)
        b = (band_id or '').lower()
        # Treat variations of peak / offpeak / shoulder identically
        if b in ('peak', 'usage_peak', 'retail_peak', 'network_peak'):
            peak_usage += float(r.kwh_used)
        elif b in ('shoulder', 'usage_shoulder', 'retail_shoulder', 'network_shoulder'):
            shoulder_usage += float(r.kwh_used)
        else:
            # offpeak or any other band falls into off_peak_usage by default
            off_peak_usage += float(r.kwh_used)
    
    # Debug: Log processing summary
    logger.info(f"Processed {processed_count} readings, total_usage: {total_usage:.4f} kWh")
    logger.info(f"Peak: {peak_usage:.4f} kWh, Off-peak: {off_peak_usage:.4f} kWh, Shoulder: {shoulder_usage:.4f} kWh")
    logger.info(f"Max kVA: {max_kva:.4f} kVA, Incentive kVA: {incentive_kva:.4f} kVA")
    
    # Approximate network usage as equal to retail usage (we have no separate network meter)
    network_peak_usage: float = peak_usage
    network_off_peak_usage: float = off_peak_usage

    # Loss factor default
    default_loss_factor = 1.0

    breakdown: Dict[str, dict] = {}
    total_cost = 0.0

    # Determine billing start date for proration
    billing_start_date = start.date()

    # Variables common across all components
    # Note: network_* variables mirror retail usage, as separate network readings are not available.
    base_vars = {
        'total_usage': total_usage,
        'peak_usage': peak_usage,
        'off_peak_usage': off_peak_usage,
        'shoulder_usage': shoulder_usage,
        'network_peak_usage': network_peak_usage,
        'network_off_peak_usage': network_off_peak_usage,
        'network_total_usage': total_usage,
        'max_kva': max_kva,
        'incentive_kva': incentive_kva,
        'days': days,
        'billing_period_start': billing_start_date.strftime("%Y-%m-%d"),
        'billing_period_end': (end.date()).strftime("%Y-%m-%d"),
    }

    for comp in components:
        comp_id = comp.get('id')
        if not comp_id:
            continue
        # Check season applicability
        season = comp.get('season')
        if season:
            try:
                from_date = datetime.strptime(season.get('from'), "%Y-%m-%d").date()
                to_date = datetime.strptime(season.get('to'), "%Y-%m-%d").date()
                # If billing period end date before season start or start date after season end, skip
                if end.date() < from_date or start.date() > to_date:
                    continue
            except Exception:
                pass
        # Determine usage variable to use for tier selection
        applies = [a.lower() for a in comp.get('applies_to', [])]
        usage_for_tier: float = 0.0
        # Map applies_to tokens to usage buckets
        if any(tag in applies for tag in ('usage_peak', 'network_peak')):
            usage_for_tier = peak_usage
        elif any(tag in applies for tag in ('usage_offpeak', 'usage_off_peak', 'network_offpeak', 'network_off_peak')):
            usage_for_tier = off_peak_usage
        elif any(tag in applies for tag in ('usage_shoulder', 'shoulder_usage', 'network_shoulder')):
            usage_for_tier = shoulder_usage
        elif any(tag in applies for tag in ('usage_total', 'total_usage', 'usage_all')):
            usage_for_tier = total_usage
        elif 'demand' in applies:
            usage_for_tier = max_kva
        elif 'incentive_demand' in applies:
            usage_for_tier = incentive_kva
        # Select rate value from schedule
        rate_val = _select_rate_value(comp.get('rate_schedule', []), usage_for_tier)
        # Convert rate to dollars per unit (prorated where needed)
        unit = comp.get('unit')
        rate_dollars = _parse_rate(unit, rate_val, days, billing_start_date)
        # Build variables for expression
        vars_for_expr = base_vars.copy()
        vars_for_expr.update({
            'rate': rate_dollars,
            'loss_factor': comp.get('loss_factor') if comp.get('loss_factor') not in (None, '') else default_loss_factor
        })
        # Evaluate calculation expression
        expr = comp.get('calculation')
        if not expr:
            continue
        try:
            # build sanitized variables for eval:
            vars_for_expr_sanitized = _build_expr_variables(vars_for_expr)

            # optional: pick allowed function whitelist (None uses safe_eval default)
            value, err = _evaluate_expression(expr, vars_for_expr_sanitized, comp_id)

            # If error occurred you may want to record debug info; engine decides to continue.
            if err:
                # record debug but continue
                logger.info("Component %s evaluation error: %s", comp_id, err)
            cost = value
        except Exception:
            # If expression fails, skip this component
            continue
        # Only include if positive cost
        if cost is None:
            continue
        try:
            cost_float = float(cost)
        except Exception:
            continue
        # Determine units used and label
        units_used: Optional[float] = None
        unit_label: Optional[str] = None
        # Determine units used and label based on applies_to
        if any(tag in applies for tag in ('usage_peak', 'network_peak')):
            units_used = peak_usage
            unit_label = 'kWh'
        elif any(tag in applies for tag in ('usage_offpeak', 'usage_off_peak', 'network_offpeak', 'network_off_peak')):
            units_used = off_peak_usage
            unit_label = 'kWh'
        elif any(tag in applies for tag in ('usage_shoulder', 'shoulder_usage', 'network_shoulder')):
            units_used = shoulder_usage
            unit_label = 'kWh'
        elif any(tag in applies for tag in ('usage_total', 'total_usage', 'usage_all')):
            units_used = total_usage
            unit_label = 'kWh'
        elif 'demand' in applies:
            units_used = max_kva
            unit_label = 'kVA'
        elif 'incentive_demand' in applies:
            units_used = incentive_kva
            unit_label = 'kVA'
        elif any(tag in applies for tag in ('fixed', 'meter', 'metering', 'ancillary')):
            # Per-day or per-meter charges use days as units
            units_used = days
            unit_label = 'days'
        else:
            # For unknown categories, use the usage selected for tiering
            units_used = usage_for_tier
            unit_label = 'unit'
        # If units_used is None, skip
        if units_used is None:
            continue

        if 'err' not in locals():
            err = None

        # build compact debug info (avoid dumping huge objects)
        debug_info = {
            "expr": expr,
            "rate_dollars": round(rate_dollars, 8),
            "units_for_tier": round(usage_for_tier, 4) if isinstance(usage_for_tier, (int, float)) else usage_for_tier,
        }
        # optionally include the sanitized variables — but avoid huge dumps
        # include only common scalars to keep logs small
        vars_subset = {}
        for k in ("total_usage", "peak_usage", "off_peak_usage", "shoulder_usage", "max_kva", "incentive_kva", "days", "rate", "loss_factor"):
            if k in vars_for_expr_sanitized:
                try:
                    vars_subset[k] = float(vars_for_expr_sanitized[k])
                except Exception:
                    vars_subset[k] = vars_for_expr_sanitized[k]
        debug_info["vars"] = vars_subset

        # cost_float may not exist if conversion failed; default to 0.0
        if 'cost_float' not in locals():
            cost_float = 0.0

        # single place to create breakdown entry
        comp_entry = {
            'units_used': round(units_used, 4) if isinstance(units_used, float) else int(units_used),
            'unit_label': unit_label,
            'cost': round(cost_float, 4),
            'debug': debug_info
        }
        if err is not None:
            comp_entry['debug']['error'] = err

        breakdown[comp_id] = comp_entry
        total_cost += cost_float

    return {
        'total_cost': round(total_cost, 4),
        'breakdown': breakdown,
        'units': 'AUD',
        'total_usage': round(total_usage, 4),
        'peak_usage': round(peak_usage, 4),
        'off_peak_usage': round(off_peak_usage, 4),
        'shoulder_usage': round(shoulder_usage, 4)
    }


def upsert_calc_run(db: Session, customer_id: int, tariff_version_id: int, start: datetime, end: datetime, checksum: str, result: dict, force: bool = False) -> int:
    """
    Upsert a CalcRun record: return existing row ID if the checksum and period
    match, otherwise create a new row.
    """
    # If force is True, always create a new calculation run
    if force:
        logger.info(f"Force=True: Creating new calculation run regardless of existing results")
    else:
        row = db.execute(
            select(CalcRun).where(
                CalcRun.customer_id == customer_id,
                CalcRun.tariff_version_id == tariff_version_id
            ).order_by(CalcRun.id.desc())
        ).scalars().first()
        if row and isinstance(row.result_summary_json, dict):
            meta = row.result_summary_json.get('_meta', {})
            if meta.get('checksum') == checksum and meta.get('start') == str(start) and meta.get('end') == str(end):
                logger.info(f"Found existing calculation run with matching checksum: {row.id}")
                return row.id
    newrow = CalcRun(
        customer_id=customer_id,
        tariff_version_id=tariff_version_id,
        status='completed',
        result_summary_json={
            '_meta': {'start': str(start), 'end': str(end), 'checksum': checksum},
            'result': result
        }
    )
    db.add(newrow)
    db.commit()
    db.refresh(newrow)
    return newrow.id
