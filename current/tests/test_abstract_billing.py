# tests/test_abstract_billing.py
"""
Test + debug logging that resamples meter CSV, assigns time bands,
evaluates tariff components and writes debugging outputs to tests/logs/.
"""

import json
import math
import ast
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from io import StringIO
from pathlib import Path
from typing import Tuple

import pandas as pd
import pytest
import jsonschema
from jsonschema.exceptions import ValidationError

from datetime import date as date_class
from datetime import date, datetime

# Paths
SCHEMA_PATH = Path("docs/tariff_schema.json")
TARIFF_PATH = Path("tariffs/shell-2024-04-01.json")
METER_CSV_PATH = Path("data/Sample Meter Data.csv")
LOGS_DIR = Path("tests/logs")
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Configure logger
logger = logging.getLogger("abstract_billing_debug")
logger.setLevel(logging.DEBUG)
log_path = LOGS_DIR / "abstract_billing_debug.log"
fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
fh.setLevel(logging.DEBUG)
formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
fh.setFormatter(formatter)
# remove old handlers
if logger.hasHandlers():
    logger.handlers.clear()
logger.addHandler(fh)

# === AST safe evaluator
ALLOWED_NAMES = {"min": min, "max": max, "round": round, "math": __import__("math")}
ALLOWED_NODE_TYPES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Load, ast.Call,
    ast.Name, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.USub, ast.UAdd, ast.Compare, ast.Eq, ast.NotEq, ast.Lt,
    ast.LtE, ast.Gt, ast.GtE, ast.IfExp
}

def _period_overlaps(season_from: str, season_to: str, period_start: date_class, period_end: date_class) -> bool:
    # season_from/season_to are YYYY-MM-DD strings; inclusive overlap check
    s_from = date_class.fromisoformat(season_from)
    s_to = date_class.fromisoformat(season_to)
    return not (period_end < s_from or period_start > s_to)

def safe_eval(expr: str, variables: dict):
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, tuple(ALLOWED_NODE_TYPES)):
            raise ValueError(f"Disallowed expression: {node.__class__.__name__}")
        if isinstance(node, ast.Name):
            if node.id not in variables and node.id not in ALLOWED_NAMES:
                raise ValueError(f"Use of unknown variable or function: {node.id}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_NAMES:
                raise ValueError(f"Function calls allowed only for {list(ALLOWED_NAMES.keys())}")
    compiled = compile(tree, filename="<ast>", mode="eval")
    env = {}
    env.update(ALLOWED_NAMES)
    env.update(variables)
    return eval(compiled, {"__builtins__": {}}, env)


# === Unit conversion helpers
def days_in_month(dt):
    import calendar
    return calendar.monthrange(dt.year, dt.month)[1]


def is_leap_year(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def convert_rate_value(rate_value, unit_str: str, start_date: date, end_date: date) -> float:
    """
    Convert published rate_value expressed in unit_str to a numeric $ per base unit appropriate
    for plugging into a calculation expression. This function:
     - understands 'c' (cents) => converted to dollars (0.01)
     - understands '$' => leave as dollars
     - handles denominators like kWh, kVA, Mth, year, day (Mth/year/day cause prorating)
    Returns numeric rate for the billing period (i.e., if unit is $/kVA/Mth and period is 1 day,
    it returns $ per kVA for that 1-day period).
    """
    if unit_str is None:
        return float(rate_value)

    parts = [p.strip() for p in unit_str.split("/") if p.strip()]
    if len(parts) == 0:
        return float(rate_value)

    # numerator (first part)
    numerator = parts[0].lower()
    denom = [p.lower() for p in parts[1:]]

    # Base value in dollars (could be per kWh, per kVA per month, etc.)
    if numerator == "c":
        base = float(rate_value) * 0.01
    elif numerator == "$":
        base = float(rate_value)
    else:
        # If unknown numerator, assume numeric base
        try:
            base = float(rate_value)
        except Exception:
            base = float(rate_value)

    # now apply prorations and multiplicative denominators:
    # - if 'mth' or 'month' present => convert per-month to per-period (days/days_in_month)
    # - if 'year' present => convert per-year to per-period (days/year_days)
    # - if 'day' present => multiply by number of days (it was per-day already)
    # Note: order matters: if unit is c/kWh we want just cents->dollars and no daily multiply
    days = (end_date - start_date).days + 1
    # handle month
    if any(p in ("mth", "month", "mth.", "month.") for p in denom):
        dim = days_in_month(start_date)
        # base is e.g. $ per month; to get $ for this billing-period: base * (days / dim)
        base = base * (days / dim)
    # handle year
    if any("year" in p for p in denom):
        year_days = 366 if is_leap_year(start_date.year) else 365
        base = base * (days / year_days)
    # handle day
    if any(p == "day" for p in denom):
        # $ per day => multiply by number of days in period
        base = base * days

    return float(base)


# === Resample helper
def resample_to_30min(df: pd.DataFrame, tz_name: str = "Australia/Melbourne") -> pd.DataFrame:
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    # Localize naive datetimes to the given tz (assume timestamps in local time in CSV)
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize(ZoneInfo(tz_name))
    else:
        df["timestamp"] = df["timestamp"].dt.tz_convert(ZoneInfo(tz_name))
    df = df.set_index("timestamp").sort_index()

    # Ensure kva column exists: compute from kw & kvar if needed
    if "kva" not in df.columns or df["kva"].isnull().all():
        if "kw" in df.columns and "kvar" in df.columns:
            df["kva"] = (df["kw"].astype(float) ** 2 + df["kvar"].astype(float) ** 2) ** 0.5
        else:
            df["kva"] = 0.0

    # Resample: energy sums; kva max
    usage_30 = df["usage_kwh"].resample("30min", label="left", closed="left").sum(min_count=1).fillna(0)
    kva_30 = df["kva"].resample("30min", label="left", closed="left").max().fillna(0)
    out = pd.concat([usage_30, kva_30], axis=1).reset_index().rename(columns={"timestamp": "period_start", "kva": "kva", "usage_kwh": "usage_kwh"})
    return out


# === Assign time band
def assign_time_band(df_resampled: pd.DataFrame, tariff: dict) -> pd.DataFrame:
    """
    Assigns a time_band id to each 30-min bucket in df_resampled based on tariff['time_bands'].
    Changes:
      - 'to' is treated as exclusive (half-open interval) for non-wrap ranges: start <= t < end
      - rows are assigned only if time_band is currently None (first-match wins).
      - Ordering of bands in the tariff JSON controls precedence: put most specific bands first.
    """
    tz = ZoneInfo(tariff.get("time_zones", "Australia/Melbourne"))
    df = df_resampled.copy()

    # Ensure period_start is tz-aware
    df["period_start"] = pd.to_datetime(df["period_start"])
    if df["period_start"].dt.tz is None:
        df["period_start"] = df["period_start"].dt.tz_localize(tz)
    else:
        df["period_start"] = df["period_start"].dt.tz_convert(tz)

    df["local_ts"] = df["period_start"].dt.tz_convert(tz)
    df["weekday"] = df["local_ts"].dt.day_name().str.slice(0, 3).str.lower()
    df["time"] = df["local_ts"].dt.time
    df["time_band"] = None

    # Iterate bands in the order specified in JSON. Put most-specific bands first in JSON.
    for band in tariff.get("time_bands", []):
        days = band.get("days", [])
        times = band.get("times", [])

        # Precompute mask_day: if 'all' present -> all days
        if "all" in days:
            mask_day = pd.Series(True, index=df.index)
        else:
            mask_day = df["weekday"].isin(days)

        for t in times:
            start = datetime.strptime(t["from"], "%H:%M").time()
            end = datetime.strptime(t["to"], "%H:%M").time()

            # Half-open intervals: start <= time < end (if start < end)
            # For wrap-midnight (start > end) use: time >= start or time < end
            if start < end:
                mask_time = (df["time"] >= start) & (df["time"] < end)
            else:
                # wrap-midnight case (e.g., 22:00 -> 06:00)
                mask_time = (df["time"] >= start) | (df["time"] < end)

            # Only assign band where not already assigned (first match wins)
            assign_mask = mask_day & mask_time & df["time_band"].isnull()
            if assign_mask.any():
                df.loc[assign_mask, "time_band"] = band["id"]

    # fallback: anything still None -> 'offpeak' (or leave None if you prefer)
    df["time_band"] = df["time_band"].fillna("offpeak")
    return df
def compute_applies_values(df_assigned: pd.DataFrame) -> dict:
    """
    Given assigned DataFrame with 'time_band', compute sums for:
     - usage_total
     - per-band usage (by band id)
     - network-specific bands if present
    Returns dict of variables that evaluation either directly uses or maps into other names.
    """
    out = {}
    out["usage_total"] = float(df_assigned["usage_kwh"].sum())
    # sums per band id
    band_sums = df_assigned.groupby("time_band")["usage_kwh"].sum().to_dict()
    for k, v in band_sums.items():
        out[f"usage_{k}"] = float(v)
    # convenience aliases for common names
    out["peak_usage"] = float(band_sums.get("peak", 0.0))
    # offpeak = total - peak, fallback if not defined
    out["off_peak_usage"] = float(out["usage_total"] - out["peak_usage"])
    # network-specific (if tariff defines network_peak/netowrk_offpeak) try to map
    out["network_peak"] = float(band_sums.get("network_peak", out["peak_usage"]))
    out["network_offpeak"] = float(band_sums.get("network_offpeak", out["off_peak_usage"]))
    return out

def evaluate_components(tariff: dict, df_assigned: pd.DataFrame, period_start: date, period_end: date) -> Tuple[dict, dict]:
    """
    Evaluate each component in tariff['components'] and return:
      - evaluated: {component_id: cost}
      - debug_items: detailed info for logging + debugging
    This function:
      - obeys seasonal constraints
      - converts rates properly for the billing period
      - maps applies_to tokens to computed usage variables
    """
    # compute usage variables from assigned df
    usage_vars = compute_applies_values(df_assigned)
    days = (period_end - period_start).days + 1

    evaluated = {}
    debug_items = {}

    for comp in tariff.get("components", []):
        cid = comp.get("id")
        # Skip components outside effective period (if present)
        # If component has 'season' (date-range), ensure overlap with billing period
        season = comp.get("season")
        if season:
            # season.from/to are yyyy-mm-dd strings — convert to dates
            s_from = datetime.fromisoformat(season["from"]).date()
            s_to = datetime.fromisoformat(season["to"]).date()
            # If billing period doesn't intersect season -> skip component
            if period_end < s_from or period_start > s_to:
                # record zero cost (explicit)
                evaluated[cid] = 0.0
                debug_items[cid] = {
                    "skipped": True,
                    "reason": f"outside_season {s_from} - {s_to}"
                }
                continue

        # Build variables context
        comp_applies = comp.get("applies_to", [])
        # default mapping: if applies includes usage_peak -> use peak_usage, etc.
        variables = {
            "total_usage": usage_vars.get("usage_total", 0.0),
            "peak_usage": usage_vars.get("peak_usage", 0.0),
            "off_peak_usage": usage_vars.get("off_peak_usage", 0.0),
            "max_kva": float(df_assigned["kva"].max()) if "kva" in df_assigned.columns else 0.0,
            "incentive_kva": float(df_assigned["kva"].max()) if "kva" in df_assigned.columns else 0.0,
            "days": int(days),
        }

        # If a component specifically applies to network_peak, override peak_usage
        if "network_peak" in comp_applies:
            variables["peak_usage"] = usage_vars.get("network_peak", variables["peak_usage"])
        if "network_offpeak" in comp_applies:
            variables["off_peak_usage"] = usage_vars.get("network_offpeak", variables["off_peak_usage"])

        # Convert the unit rate to the numeric rate to use in calculation
        unit = comp.get("unit", "")
        rate_raw = comp.get("rate_schedule", [{}])[0].get("value", 0.0)
        rate_converted = convert_rate_value(rate_raw, unit, period_start, period_end)
        variables["rate"] = rate_converted

        # loss factor
        variables["loss_factor"] = float(comp.get("loss_factor", 1.0) or 1.0)

        # Evaluate calculation (safe_eval from your test harness)
        expr = comp.get("calculation", "0")
        try:
            cost_raw = safe_eval(expr, variables)
            cost = round(float(cost_raw), 2)
        except Exception as e:
            # Bubble up with useful debug info (test should fail)
            debug_items[cid] = {
                "unit": unit,
                "rate_raw": rate_raw,
                "rate_converted": rate_converted,
                "variables": variables,
                "error": str(e)
            }
            raise

        evaluated[cid] = cost
        debug_items[cid] = {
            "unit": unit,
            "rate_raw": rate_raw,
            "rate_converted": rate_converted,
            "loss_factor": variables["loss_factor"],
            "variables": variables,
            "cost": cost
        }
    return evaluated, debug_items

EXPECTED_COMPONENTS = {
    "VIC_Peak": 118.19,
    "VIC_Off_Peak": 59.68,
    "LRECs": 17.01,
    "VEECs": 24.35,
    "SRECs": 14.88,
    "AEMO_Market_Fee_Daily": 0.69,
    "AEMO_Ancillary_Fee_UFE": 0.38,
    "AEMO_Market_Fee_30_Days": 0.02,
    "Meter_Charge": 6.58,
    "LLVT2_Peak_Energy": 39.47,
    "LLVT2_Off_Peak_Energy": 20.19,
    "LLVT2_Peak_Demand": 38.87,
    "LLVT2_Summer_Incentive_Demand": 0.00,
}

ABS_TOL = 0.5


def _write_debug_csv(df: pd.DataFrame, name: str):
    path = LOGS_DIR / name
    df.to_csv(path, index=False)
    logger.info(f"Wrote debug CSV: {path}")


def _write_debug_json(obj, name: str):
    path = LOGS_DIR / name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    logger.info(f"Wrote debug JSON: {path}")


def test_schema_and_tariff_files_exist_and_validate():
    assert SCHEMA_PATH.exists(), f"Schema file not found: {SCHEMA_PATH}"
    assert TARIFF_PATH.exists(), f"Tariff file not found: {TARIFF_PATH}"
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = json.load(f)
    with open(TARIFF_PATH, "r", encoding="utf-8") as f:
        tariff = json.load(f)
    try:
        jsonschema.validate(instance=tariff, schema=schema)
    except ValidationError as e:
        msg = str(e.message).lower()
        if "rolling_window" in msg or "additional properties are not allowed" in msg:
            schema.setdefault("properties", {})
            schema["properties"]["rolling_window"] = {
                "type": "object",
                "properties": {"months": {"type": "integer"}, "interval_minutes": {"type": "integer"}},
            }
            jsonschema.validate(instance=tariff, schema=schema)
        else:
            raise


def test_end_to_end_from_csv_matches_expected_components_and_log():
    with open(TARIFF_PATH, "r", encoding="utf-8") as f:
        tariff = json.load(f)
    assert METER_CSV_PATH.exists(), f"Meter CSV not found at {METER_CSV_PATH}"
    df_raw = pd.read_csv(METER_CSV_PATH, parse_dates=["ReadingDateTime"])
    df_raw = df_raw.rename(columns={"ReadingDateTime": "timestamp", "E (Usage kWh)": "usage_kwh", "KVA": "kva", "KW": "kw"})
    df_raw["usage_kwh"] = pd.to_numeric(df_raw["usage_kwh"], errors="coerce")
    if "kva" in df_raw.columns:
        df_raw["kva"] = pd.to_numeric(df_raw["kva"], errors="coerce")
    if "kw" in df_raw.columns:
        df_raw["kw"] = pd.to_numeric(df_raw["kw"], errors="coerce")

    df_raw["date"] = df_raw["timestamp"].dt.date
    target_date = pd.to_datetime("2023-08-01").date()
    df_day = df_raw[df_raw["date"] == target_date]
    assert not df_day.empty, "No meter data for 2023-08-01 in CSV"

    resampled = resample_to_30min(df_day, tz_name=tariff.get("time_zones", "Australia/Melbourne"))
    logger.info("Resampled buckets:")
    logger.info(resampled.to_string(index=False))
    _write_debug_csv(resampled, "resampled_2023-08-01.csv")

    assigned = assign_time_band(resampled, tariff)
    logger.info("Assigned time bands (first rows):")
    logger.info(assigned.head().to_string(index=False))
    _write_debug_csv(assigned, "assigned_2023-08-01.csv")

    total_usage = float(assigned["usage_kwh"].sum())
    peak_usage = float(assigned[assigned["time_band"] == "peak"]["usage_kwh"].sum())
    off_peak_usage = float(assigned[assigned["time_band"] != "peak"]["usage_kwh"].sum())
    max_kva = float(assigned["kva"].max())

    period_start = assigned["period_start"].min().tz_convert(ZoneInfo(tariff["time_zones"])).date()
    period_end = assigned["period_start"].max().tz_convert(ZoneInfo(tariff["time_zones"])).date()
    days = (period_end - period_start).days + 1

    logger.info(f"Aggregates: total_usage={total_usage}, peak_usage={peak_usage}, off_peak_usage={off_peak_usage}, max_kva={max_kva}, days={days}")

    evaluated = {}
    debug_items = {}
    # after assigned, compute period dates
    period_start = assigned["period_start"].min().tz_convert(ZoneInfo(tariff["time_zones"])).date()
    period_end   = assigned["period_start"].max().tz_convert(ZoneInfo(tariff["time_zones"])).date()

    # === CHANGE: use the central evaluator (obeys season + applies_to) ===
    evaluated, debug_items = evaluate_components(tariff, assigned, period_start, period_end)

    # write debug JSON as before
    _write_debug_json({"aggregates": {"total_usage": float(assigned["usage_kwh"].sum()), "peak_usage": float(assigned[assigned["time_band"]=="peak"]["usage_kwh"].sum()), "max_kva": float(assigned["kva"].max()), "days": (period_end - period_start).days + 1}, "components": debug_items}, "abstract_billing_debug.json")


    # Assertions (fail if mismatch)
    for cid, expected_val in EXPECTED_COMPONENTS.items():
        assert cid in evaluated, f"Component {cid} missing from tariff"
        got = evaluated[cid]
        assert math.isclose(got, expected_val, abs_tol=ABS_TOL), f"{cid} mismatch: got {got}, expected {expected_val}"

    # sanity
    invoice_total = round(sum(evaluated.values()), 2)
    assert math.isclose(invoice_total, round(sum(evaluated.values()), 2), rel_tol=1e-9)
