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
from ..safe_eval import safe_eval as safe_eval_core, UnsafeExpression as UnsafeExpr
from decimal import Decimal
import numbers
from datetime import datetime, date, timezone, timedelta
from zoneinfo import ZoneInfo
import math
import ast
import calendar
import json as _json
import types
import logging
from logging import FileHandler, StreamHandler, Formatter
from typing import Dict, Any, Optional, Callable, Tuple
import pathlib

from sqlalchemy import select, and_
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..models import TariffVersion, MeterReading, CalcRun
from .timeband import assign_band

import os

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]  # root/current/src/..
DEFAULT_TARIFF_INDEX = PROJECT_ROOT / "frontend" / "public" / "tariffs_index.json"
# fallback locations (check your repo structure and adjust if needed)
ALT_TARIFF_INDEX = PROJECT_ROOT / "public" / "tariffs_index.json"

LOG_DIR = os.environ.get("CALC_LOG_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "logs"))
os.makedirs(LOG_DIR, exist_ok=True)
logfile = os.path.join(LOG_DIR, "calc_debug.log")

# configure module logger explicitly
logger = logging.getLogger("calc")   # stable, module-independent name
logger.setLevel(logging.DEBUG)
# remove any existing handlers (avoid duplicates)
for h in list(logger.handlers):
    logger.removeHandler(h)

fh = FileHandler(logfile, mode='a')
fh.setLevel(logging.DEBUG)
fh.setFormatter(Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
logger.addHandler(fh)

sh = StreamHandler()
sh.setLevel(logging.INFO)
sh.setFormatter(Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
logger.addHandler(sh)

logger.propagate = False   # keep control of formatting/handlers
logger.info("calc logger initialized, logging to %s", logfile)
logger.info("calc.py loaded from: %s", __file__)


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

def _sanitize_for_json(obj):
    """
    Recursively convert obj into JSON-serializable structures:
      - dict/list/tuple -> recursively sanitize
      - primitives (None, str, int, float, bool) -> keep
      - modules, functions, objects -> convert to str()
    """
    # primitives and None
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    # dict
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            try:
                key = str(k)
            except Exception:
                continue
            out[key] = _sanitize_for_json(v)
        return out
    # list / tuple / set
    if isinstance(obj, (list, tuple, set)):
        return [_sanitize_for_json(i) for i in obj]
    # module / function / other callables -> stringify
    if isinstance(obj, types.ModuleType) or isinstance(obj, types.FunctionType) or callable(obj):
        try:
            return str(obj)
        except Exception:
            return repr(obj)
    # Numeric-like SQLAlchemy types (Decimal) - let JSON handle them by converting to floats/strings
    try:
        # final fallback: try to convert to primitive
        if hasattr(obj, "isoformat"):  # datetime/date -> isoformat
            return obj.isoformat()
        return str(obj)
    except Exception:
        return None
    
def ensure_tariff_version_exists(db, tariff_version_id, fallback_meta=None):
    tv = db.query(TariffVersion).filter_by(id=tariff_version_id).first()
    if tv:
        return tv.id
    # If missing, try to create from available metadata (fallback_meta)
    if fallback_meta:
        tv = TariffVersion(
            id=tariff_version_id,                          # if your model allows manual id
            provider=fallback_meta.get('provider'),
            tariff_code=fallback_meta.get('tariff_code'),
            version=fallback_meta.get('version'),
            effective_from=fallback_meta.get('effective_from')
        )
        db.add(tv)
        db.flush()  # ensure tv.id available
        return tv.id
    # Otherwise return None (caller handles error)
    return None

# TODO: allowed functions need to be passed in from config or higher-level module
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
        "max_kva", "max_kw", "incentive_kva", "rate", "loss_factor", "days",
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
    
    for opt in ("usage_controlled", "usage_manually_measured", "usage_all", "usage_total"):
        if opt in base_vars and opt not in v_clean:
            try:
                v_clean[opt] = _to_number(base_vars[opt])
            except Exception:
                logger.warning("Non-numeric variable %s=%s; coercing to 0.0", opt, base_vars[opt])
                v_clean[opt] = 0.0

    return v_clean

from typing import Union

def _evaluate_expression(expr: str, variables: Dict[str, Any], comp_id: str = "") -> Tuple[float, Union[Dict[str, str], None]]:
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


def calculate_bill(db, customer_id, tariff_version_id, start, end, tariff_override: dict | None = None):
    """
    If tariff_override is provided, use it (it is already the merged canonical JSON for the chosen plan).
    Otherwise, fall back to loading the canonical tariff JSON from the DB as before.
    """
    if tariff_override:
        canonical = tariff_override
    else:
        # original fetch-from-db code
        tv = db.get(TariffVersion, tariff_version_id)
        canonical = tv.canonical_json if tv else {}
    components = canonical.get("components", [])
    
    time_bands = canonical.get("time_bands", [])

    tz_name = canonical.get("timezone") or canonical.get("time_zones") or "Australia/Melbourne"
    LOCAL_TZ = ZoneInfo(tz_name)

    def to_local_naive_from_input(dt):
        """Convert input dt (maybe aware) to tariff local naive wall-time."""
        if dt is None:
            return None
        if dt.tzinfo is None:
            # already naive: assume it's tariff local wall time
            return dt
        # aware -> convert to tariff local -> drop tzinfo
        return dt.astimezone(LOCAL_TZ).replace(tzinfo=None)

    # Convert API inputs into tariff-local naive datetimes (to match 'timestamp without time zone' DB)
    start_local_naive = to_local_naive_from_input(start)
    end_local_naive   = to_local_naive_from_input(end)

    logger.info("Querying DB using naive-local bounds: %s -> %s (tz=%s)", start_local_naive, end_local_naive, LOCAL_TZ)

    logger.info("TARIFF timezone=%s, time_bands_count=%d", tz_name, len(time_bands))
    if len(time_bands) > 0:
        logger.info("time_bands[0]=%s", time_bands[0])
    # show up to first 50 readings and assigned band


    # Query DB by naive-local bounds (this matches timestamp WITHOUT time zone columns)
    readings = db.execute(
        select(MeterReading).where(
            MeterReading.customer_id == customer_id,
            MeterReading.timestamp >= start_local_naive,
            MeterReading.timestamp < end_local_naive
        ).order_by(MeterReading.timestamp.asc())
    ).scalars().all()

    if len(readings) == 0:
        logger.info("No readings using converted bounds — trying treating request timestamps as local-naive (drop tz info).")
        # fallback: treat original start/end as naive local wall time (i.e. drop tzinfo without conversion)
        if start.tzinfo is not None:
            start_local_naive = start.replace(tzinfo=None)
        if end.tzinfo is not None:
            end_local_naive = end.replace(tzinfo=None)
        readings = db.execute(
            select(MeterReading).where(
                MeterReading.customer_id == customer_id,
                MeterReading.timestamp >= start_local_naive,
                MeterReading.timestamp < end_local_naive
            ).order_by(MeterReading.timestamp.asc())
        ).scalars().all()
        if readings:
            logger.warning("Found %d readings using fallback naive-local bounds (client-provided offset may be wrong).", len(readings))


    # If nothing found, fallback to naive-local comparison (legacy timestamp without timezone)
    if len(readings) == 0:
        logger.info("No readings found with UTC-aware bounds; trying naive-local fallback")
        readings = db.execute(
            select(MeterReading).where(
                MeterReading.customer_id == customer_id,
                MeterReading.timestamp >= start_local_naive,
                MeterReading.timestamp < end_local_naive
            ).order_by(MeterReading.timestamp.asc())
        ).scalars().all()
        if len(readings) > 0:
            logger.warning("Found %d readings using naive-local fallback (legacy DB timestamps)", len(readings))

    # Log a quick summary of reading times to help debugging
    if len(readings) > 0:
        first_ts = readings[0].timestamp
        last_ts = readings[-1].timestamp
        logger.info("Found %d readings: first=%s last=%s (first.tz=%s)", len(readings), first_ts, last_ts, getattr(first_ts, "tzinfo", None))
    else:
        logger.info("No meter readings returned for customer %s period %s -> %s", customer_id, start, end)

    for r in readings[:50]:
        ts = r.timestamp
        if getattr(ts, "tzinfo", None) is None:
            local_naive = ts
            local_aware = ts.replace(tzinfo=LOCAL_TZ)
        else:
            local_aware = ts.astimezone(LOCAL_TZ)
            local_naive = local_aware.replace(tzinfo=None)
        try:
            band_naive = assign_band(local_naive, canonical)
        except Exception as e:
            band_naive = f"assign_naive_error: {e}"
        try:
            band_aware = assign_band(local_aware, canonical)
        except Exception as e:
            band_aware = f"assign_aware_error: {e}"
        logger.debug("DBG_READING id=%s stored=%s tzinfo=%s local_naive=%s local_aware=%s band_naive=%s band_aware=%s",
                    getattr(r, "id", None),
                    ts, getattr(ts, "tzinfo", None),
                    getattr(local_naive, "isoformat", lambda: str(local_naive))(),
                    getattr(local_aware, "isoformat", lambda: str(local_aware))(),
                    band_naive, band_aware)

    if start_local_naive is None or end_local_naive is None:
        # fallback to one day
        days = 1
    else:
        elapsed_seconds = (end_local_naive - start_local_naive).total_seconds()
        # protect against negative or zero spans
        if elapsed_seconds <= 0:
            days = 1
        else:
            # keep previous behaviour (ceil to ensure partial days count)
            days = max(1, int(math.ceil(elapsed_seconds / 86400.0)))

    logger.info("Billing period days=%d", days)

    # DEBUG: show first N assignments
    for i, sample in enumerate(readings[:48]):
        try:
            ts = sample.timestamp
            # Convert to local naive used by assign_band (matching your existing logic)
            if getattr(ts, "tzinfo", None) is None:
                local_ts = ts
            else:
                local_ts = ts.astimezone(LOCAL_TZ).replace(tzinfo=None)
            band = assign_band(local_ts, canonical)
        except Exception as e:
            band = f"err:{e}"
        logger.info("DBG sample id=%s stored=%s local_ts=%s -> band=%s kwh=%s",
                    getattr(sample, "id", None), ts, local_ts, band, getattr(sample, "kwh_used", None))



    # If later code expects start_local / end_local variables, provide them from the naive local forms
    start_local = start_local_naive
    end_local = end_local_naive

    # Aggregate usage (kWh) by band and track kVA demand
    total_usage: float = 0.0
    peak_usage: float = 0.0
    off_peak_usage: float = 0.0
    shoulder_usage: float = 0.0
    max_kva: float = 0.0
    max_kw: float = 0.0
    incentive_kva: float = 0.0
    
    # Debug: Track processed readings
    processed_count = 0
    
    logger.info(f"Starting calculation for customer {customer_id}, tariff {tariff_version_id}")
    logger.info(f"Period: {start} to {end}")
    logger.info(f"Found {len(readings)} meter readings from database")
    
    for r in readings:
        total_usage += float(r.kwh_used)
        processed_count += 1
        
        if getattr(r, "kva_demand", None) is not None:
            kva_value = float(r.kva_demand)
            max_kva = max(max_kva, kva_value)
            incentive_kva = max(incentive_kva, kva_value)

        if getattr(r, "kw", None) is not None:
            try:
                kw_val = float(r.kw)
                max_kw = max(max_kw, kw_val)
            except Exception:
                # ignore non-numeric kw entries
                pass

        ts = r.timestamp
        if getattr(ts, "tzinfo", None) is None:
            # assume stored as local naive wall-time
            local_ts = ts
        else:
            local_ts = ts.astimezone(LOCAL_TZ).replace(tzinfo=None)
        band_id = assign_band(local_ts, canonical)
        b = (band_id or '').lower()

        # Robust classification: check for keywords inside the band id
        # common patterns in canonical tariffs: 'peak', 'shoulder', 'offpeak', 'off', 'all'
        if 'offpeak' in b or 'off' in b or b == 'all' or 'idle' in b:
            # Check for the full 'offpeak' or 'off' keyword first
            off_peak_usage += float(r.kwh_used)
        elif 'shoulder' in b:
            # Check for shoulder
            shoulder_usage += float(r.kwh_used)
        elif 'peak' in b:
            # Check for any remaining bands that contain 'peak' (e.g., 'super_peak' or 'peak')
            peak_usage += float(r.kwh_used)
        else:
            # Unknown band label — treat as off-peak but log for later audit
            logger.debug("Unrecognized band '%s' for timestamp %s; treating as off-peak", band_id, r.timestamp)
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
    billing_start_date = start_local.date()

    # Variables common across all components
    # Note: network_* variables mirror retail usage, as separate network readings are not available.
    # TODO: readings are hard-coded, use naming convention if available in future
    base_vars = {
        'total_usage': total_usage,
        'peak_usage': peak_usage,
        'off_peak_usage': off_peak_usage,
        'shoulder_usage': shoulder_usage,
        'network_peak_usage': network_peak_usage,
        'network_off_peak_usage': network_off_peak_usage,
        'network_total_usage': total_usage,
        'max_kva': max_kva,
        'max_kw': max_kw,
        'incentive_kva': incentive_kva,
        'days': days,
        'billing_period_start': billing_start_date.strftime("%Y-%m-%d"),
        'billing_period_end': (end_local.date()).strftime("%Y-%m-%d"),
        # Defaults for optional / variant-specific usage buckets
        # TODO: these may be populated from meter readings if available in future
        'usage_controlled': 0.0,
        'usage_manually_measured': 0.0,
        'usage_all': total_usage,   # variant alias
        'usage_total': total_usage,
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
            'debug': debug_info,
            'label': comp.get('label') or comp_id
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

def find_meta_on_disk(tariff_version_id: int):
    """
    Try to find metadata for a tariff_version_id from a local tariffs_index.json.
    Returns a dict with keys provider, tariff_code, version, effective_from OR None.
    This is a best-effort helper — missing file or missing id returns None.
    """
    paths = [DEFAULT_TARIFF_INDEX, ALT_TARIFF_INDEX, PROJECT_ROOT / "tariffs_index.json"]
    for p in paths:
        try:
            if p.exists():
                with p.open("r", encoding="utf-8") as fh:
                    data = json.load(fh)
                # tariffs_index.json shape assumed: { "Provider Name": [ { "tariff_version_id": 3, "file": "...", "tariff_code": "...", ...}, ... ], ... }
                for provider, plans in (data.items() if isinstance(data, dict) else []):
                    for plan in plans or []:
                        try:
                            if int(plan.get("tariff_version_id", -1)) == int(tariff_version_id):
                                return {
                                    "provider": provider,
                                    "tariff_code": plan.get("tariff_code") or plan.get("file"),
                                    "version": plan.get("version") or plan.get("file"),
                                    "effective_from": plan.get("effective_from") or None,
                                }
                        except Exception:
                            continue
        except Exception as e:
            logger.debug("find_meta_on_disk: error reading %s: %s", p, e)
    return None

def upsert_calc_run(db: Session, customer_id: int, tariff_version_id: int,
                    start: datetime, end: datetime, checksum, result: dict, force: bool = False) -> int:
    """
    Upsert a CalcRun record:
      - if an existing run for same customer/tariff has matching checksum & period -> return existing id
      - otherwise create a new calc_run row with sanitized JSONB payload and checksum coerced to text
    Note: checksum may be any object (defensive) — it will be coerced to str() before persisting.
    """
    # Try returning existing run when not forced
    if not force:
        try:
            row = db.execute(
                select(CalcRun).where(
                    CalcRun.customer_id == customer_id,
                    CalcRun.tariff_version_id == tariff_version_id
                ).order_by(CalcRun.id.desc())
            ).scalars().first()
            if row and isinstance(row.result_summary_json, dict):
                meta = row.result_summary_json.get('_meta', {})
                if meta.get('checksum') == str(checksum) and meta.get('start') == str(start) and meta.get('end') == str(end):
                    logger.info("Found existing calculation run with matching checksum: %s", row.id)
                    return row.id
        except Exception:
            # don't fail the flow if lookup has unexpected structure — proceed to insert
            logger.exception("Error checking existing calc_run; will insert new run")

    # Best-effort ensure tariff_version exists (caller should ensure tariff_version_id valid)
    tv_id = ensure_tariff_version_exists(db, tariff_version_id, fallback_meta=None)
    if tv_id is None:
        raise ValueError(f"Missing tariff_version {tariff_version_id}; cannot record calc_run.")

    # Build sanitized summary payload
    result_summary = {
        "_meta": {
            "start": str(start),
            "end": str(end),
            "checksum": str(checksum) if checksum is not None else None
        },
        "result": result
    }

    sanitized = _sanitize_for_json(result_summary)

    # Log a preview (trim to avoid huge logs)
    try:
        preview = _json.dumps(sanitized)[:4000]
        logger.debug("Persisting calc_run (sanitized preview): %s", preview)
    except Exception:
        logger.debug("Persisting calc_run (sanitized) - failed to JSON-dump preview")

    # Persist
    newrow = CalcRun(
        tariff_version_id=tv_id,
        customer_id=customer_id,
        status='completed',
        result_summary_json=sanitized,
        checksum=str(checksum) if checksum is not None else None
    )
    db.add(newrow)
    try:
        db.commit()
        db.refresh(newrow)
    except IntegrityError:
        db.rollback()
        logger.exception("IntegrityError while inserting calc_run")
        raise
    return newrow.id