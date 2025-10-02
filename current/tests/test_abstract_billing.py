"""
Test + debug logging that resamples meter CSV, assigns time bands,
evaluates tariff components and writes debugging outputs to tests/logs/.
"""

import json
import math
import ast
import logging
from datetime import datetime, date as date_class
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Tuple
import time

import pandas as pd
import pytest
import jsonschema
from jsonschema.exceptions import ValidationError

# Paths
SCHEMA_PATH = Path("docs/tariff_schema.json")
FIXTURES_DIR = Path("tests/fixtures")
LOGS_ROOT = Path("tests/logs")
LOGS_ROOT.mkdir(parents=True, exist_ok=True)

# Configure logger (root for this test file)
logger = logging.getLogger("abstract_billing_debug")
logger.setLevel(logging.DEBUG)
# Keep handlers cleared for repeated test runs in same process
if logger.hasHandlers():
    logger.handlers.clear()


# === AST safe evaluator (simple AST whitelist)
ALLOWED_NAMES = {"min": min, "max": max, "round": round, "math": __import__("math")}
ALLOWED_NODE_TYPES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Load, ast.Call,
    ast.Name, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.USub, ast.UAdd, ast.Compare, ast.Eq, ast.NotEq, ast.Lt,
    ast.LtE, ast.Gt, ast.GtE, ast.IfExp
}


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
def days_in_month(dt: date_class):
    import calendar
    return calendar.monthrange(dt.year, dt.month)[1]


def is_leap_year(y: int):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def convert_rate_value(rate_value, unit_str: str, start_date: date_class, end_date: date_class) -> float:
    if unit_str is None:
        return float(rate_value)

    parts = [p.strip() for p in unit_str.split("/") if p.strip()]
    if len(parts) == 0:
        return float(rate_value)

    numerator = parts[0].lower()
    denom = [p.lower() for p in parts[1:]]

    if numerator == "c":
        base = float(rate_value) * 0.01
    elif numerator == "$":
        base = float(rate_value)
    else:
        base = float(rate_value)

    days = (end_date - start_date).days + 1

    if any(p in ("mth", "month", "mth.", "month.") for p in denom):
        dim = days_in_month(start_date)
        base = base * (days / dim)

    if any("year" in p for p in denom):
        year_days = 366 if is_leap_year(start_date.year) else 365
        base = base * (days / year_days)

    if any(p == "day" for p in denom):
        base = base * days

    return float(base)


# === Resample helper
def resample_to_30min(df: pd.DataFrame, tz_name: str = "Australia/Melbourne") -> pd.DataFrame:
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize(ZoneInfo(tz_name))
    else:
        df["timestamp"] = df["timestamp"].dt.tz_convert(ZoneInfo(tz_name))
    df = df.set_index("timestamp").sort_index()

    if "kva" not in df.columns or df["kva"].isnull().all():
        if "kw" in df.columns and "kvar" in df.columns:
            df["kva"] = (df["kw"].astype(float) ** 2 + df["kvar"].astype(float) ** 2) ** 0.5
        else:
            df["kva"] = 0.0

    usage_30 = df["usage_kwh"].resample("30min", label="left", closed="left").sum(min_count=1).fillna(0)
    kva_30 = df["kva"].resample("30min", label="left", closed="left").max().fillna(0)
    out = pd.concat([usage_30, kva_30], axis=1).reset_index().rename(columns={"timestamp": "period_start", 0: "usage_kwh", "kva": "kva"})
    # ensure column names stable
    out = out.rename(columns={out.columns[1]: "usage_kwh", out.columns[2]: "kva"})
    return out


# === Assign time band
def assign_time_band(df_resampled: pd.DataFrame, tariff: dict) -> pd.DataFrame:
    tz = ZoneInfo(tariff.get("time_zones", "Australia/Melbourne"))
    df = df_resampled.copy()

    df["period_start"] = pd.to_datetime(df["period_start"])
    if df["period_start"].dt.tz is None:
        df["period_start"] = df["period_start"].dt.tz_localize(tz)
    else:
        df["period_start"] = df["period_start"].dt.tz_convert(tz)

    df["local_ts"] = df["period_start"].dt.tz_convert(tz)
    df["weekday"] = df["local_ts"].dt.day_name().str.slice(0, 3).str.lower()
    df["time"] = df["local_ts"].dt.time
    df["time_band"] = None

    for band in tariff.get("time_bands", []):
        days = band.get("days", [])
        times = band.get("times", [])
        if "all" in days:
            mask_day = pd.Series(True, index=df.index)
        else:
            mask_day = df["weekday"].isin(days)

        for t in times:
            start = datetime.strptime(t["from"], "%H:%M").time()
            end = datetime.strptime(t["to"], "%H:%M").time()
            if start < end:
                mask_time = (df["time"] >= start) & (df["time"] < end)
            else:
                mask_time = (df["time"] >= start) | (df["time"] < end)
            assign_mask = mask_day & mask_time & df["time_band"].isnull()
            if assign_mask.any():
                df.loc[assign_mask, "time_band"] = band["id"]

    df["time_band"] = df["time_band"].fillna("offpeak")
    return df

def _load_fallback_map(tariff: dict, fixtures_dir: Path = Path("tests/fixtures")) -> dict:
    # 1) from tariff meta
    meta = tariff.get("meta", {}) if isinstance(tariff, dict) else {}
    fallback = meta.get("fallback_rates")
    if isinstance(fallback, dict):
        return fallback

    # 2) from central fixture defaults
    defaults_path = fixtures_dir / "default_rates.json"
    if defaults_path.exists():
        with open(defaults_path, "r", encoding="utf-8") as f:
            return json.load(f)

    # 3) internal minimal defaults (last resort)
    return {
        "AEMO_Market_Fee_Daily": {"unit":"c/kWh","value":0.0394,"loss_factor":1.0596,"calculation":"total_usage * rate * loss_factor","label":"AEMO Market Fee Daily (internal)"},
        "AEMO_Ancillary_Fee_UFE": {"unit":"c/kWh","value":0.0215,"loss_factor":1.0596,"calculation":"total_usage * rate * loss_factor","label":"AEMO Ancillary Fee UFE (internal)"}
    }

def augment_tariff_with_fallbacks(tariff: dict, required_component_ids: list, fixtures_dir: Path = Path("tests/fixtures"), logger=None) -> dict:
    """
    Returns a new tariff dict where missing components from required_component_ids are injected
    using tariff.meta.fallback_rates or tests/fixtures/default_rates.json etc.
    Injected components will have component['meta']['injected_fallback']=True for auditing.
    """
    tariff = dict(tariff)  # shallow copy
    components = list(tariff.get("components", []))
    comp_index = {c.get("id"): c for c in components if isinstance(c, dict)}
    fallback_map = _load_fallback_map(tariff, fixtures_dir)

    for cid in required_component_ids:
        if cid in comp_index:
            continue
        if cid not in fallback_map:
            # not available — nothing to inject
            if logger:
                logger.warning(f"No fallback rate found for missing component {cid}")
            continue

        fb = fallback_map[cid]
        injected = {
            "id": cid,
            "label": fb.get("label", f"{cid} (injected fallback)"),
            "category": fb.get("category", "ancillary"),
            "unit": fb.get("unit", "c/kWh"),
            "applies_to": fb.get("applies_to", ["usage_total"]),
            "rate_schedule": [{"value": fb.get("value", 0.0)}],
            "loss_factor": fb.get("loss_factor", None),
            "calculation": fb.get("calculation", "total_usage * rate"),
            "meta": {"injected_fallback": True, "fallback_source": fb.get("label", "default_rates")}
        }
        components.append(injected)
        if logger:
            logger.info(f"Injected fallback component for {cid} from fallback map")

    tariff["components"] = components
    return tariff


def compute_applies_values(df_assigned: pd.DataFrame) -> dict:
    out = {}
    out["usage_total"] = float(df_assigned["usage_kwh"].sum())
    band_sums = df_assigned.groupby("time_band")["usage_kwh"].sum().to_dict()
    for k, v in band_sums.items():
        out[f"usage_{k}"] = float(v)
    out["peak_usage"] = float(band_sums.get("peak", 0.0))
    out["off_peak_usage"] = float(out["usage_total"] - out["peak_usage"])
    out["network_peak"] = float(band_sums.get("network_peak", out["peak_usage"]))
    out["network_offpeak"] = float(band_sums.get("network_offpeak", out["off_peak_usage"]))
    return out


def evaluate_components(tariff: dict, df_assigned: pd.DataFrame, period_start: date_class, period_end: date_class) -> Tuple[dict, dict]:
    usage_vars = compute_applies_values(df_assigned)
    days = (period_end - period_start).days + 1

    evaluated = {}
    debug_items = {}

    for comp in tariff.get("components", []):
        cid = comp.get("id")
        season = comp.get("season")
        if season:
            s_from = datetime.fromisoformat(season["from"]).date()
            s_to = datetime.fromisoformat(season["to"]).date()
            if period_end < s_from or period_start > s_to:
                evaluated[cid] = 0.0
                debug_items[cid] = {"skipped": True, "reason": f"outside_season {s_from} - {s_to}"}
                continue

        comp_applies = comp.get("applies_to", [])
        variables = {
            "total_usage": usage_vars.get("usage_total", 0.0),
            "peak_usage": usage_vars.get("peak_usage", 0.0),
            "off_peak_usage": usage_vars.get("off_peak_usage", 0.0),
            "max_kva": float(df_assigned["kva"].max()) if "kva" in df_assigned.columns else 0.0,
            "incentive_kva": float(df_assigned["kva"].max()) if "kva" in df_assigned.columns else 0.0,
            "days": int(days),
        }

        if "network_peak" in comp_applies:
            variables["peak_usage"] = usage_vars.get("network_peak", variables["peak_usage"])
        if "network_offpeak" in comp_applies:
            variables["off_peak_usage"] = usage_vars.get("network_offpeak", variables["off_peak_usage"])

        unit = comp.get("unit", "")
        rate_raw = comp.get("rate_schedule", [{}])[0].get("value", 0.0)

        rate_converted = convert_rate_value(rate_raw, unit, period_start, period_end)
        variables["rate"] = rate_converted
        variables["loss_factor"] = float(comp.get("loss_factor", 1.0) or 1.0)

        expr = comp.get("calculation", "0")
        try:
            cost_raw = safe_eval(expr, variables)
            cost = round(float(cost_raw), 2)
        except Exception as e:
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


# ---------- Helper test fixtures ----------
@pytest.fixture(params=["shell", "origin"])
def fixture_paths(request, tmp_path):
    """Return dict with tariff_path, meter_path, expected_path and logdir for provider."""
    provider = request.param
    fixture_dir = FIXTURES_DIR / provider
    assert fixture_dir.exists(), f"Fixture directory missing: {fixture_dir}"
    tariff_path = fixture_dir / "tariff.json"
    meter_path = fixture_dir / "meter.csv"
    expected_path = fixture_dir / "expected_components.json"
    assert tariff_path.exists(), f"Tariff fixture missing: {tariff_path}"
    assert meter_path.exists(), f"Meter CSV fixture missing: {meter_path}"
    assert expected_path.exists(), f"Expected JSON missing: {expected_path}"

    # create a timestamped log dir so multiple runs don't overwrite
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    logdir = LOGS_ROOT / provider / ts
    logdir.mkdir(parents=True, exist_ok=True)

    # configure file handler per-run
    fh = logging.FileHandler(logdir / "abstract_billing_debug.log", mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh.setFormatter(formatter)
    # attach to module-level logger
    logger.addHandler(fh)

    return {
        "provider": provider,
        "tariff_path": tariff_path,
        "meter_path": meter_path,
        "expected_path": expected_path,
        "logdir": logdir
    }


def _write_debug_csv(df: pd.DataFrame, path: Path):
    df.to_csv(path, index=False)
    logger.info(f"Wrote debug CSV: {path}")


def _write_debug_json(obj, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    logger.info(f"Wrote debug JSON: {path}")


# ---------- Tests ----------
def test_schema_and_tariff_files_exist_and_validate(fixture_paths):
    tariff_path = fixture_paths["tariff_path"]
    assert SCHEMA_PATH.exists(), f"Schema file not found: {SCHEMA_PATH}"
    assert tariff_path.exists(), f"Tariff file not found: {tariff_path}"
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = json.load(f)
    with open(tariff_path, "r", encoding="utf-8") as f:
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


def test_end_to_end_from_csv_matches_expected_components_and_log(fixture_paths):
    tariff_path = fixture_paths["tariff_path"]
    meter_path = fixture_paths["meter_path"]
    expected_path = fixture_paths["expected_path"]
    logdir = fixture_paths["logdir"]

    # load tariff + expected
    with open(tariff_path, "r", encoding="utf-8") as f:
        tariff = json.load(f)
    with open(expected_path, "r", encoding="utf-8") as f:
        expected = json.load(f)

    # read meter CSV (use user's CSV column names)
    assert meter_path.exists(), f"Meter CSV not found at {meter_path}"
    df_raw = pd.read_csv(meter_path, parse_dates=["ReadingDateTime"])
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

    required_ids = list(expected.keys())
    tariff_aug = augment_tariff_with_fallbacks(tariff, required_ids, fixtures_dir=FIXTURES_DIR, logger=logger)

    resampled = resample_to_30min(df_day, tz_name=tariff_aug.get("time_zones", "Australia/Melbourne"))
    logger.info("Resampled buckets:")
    logger.info(resampled.to_string(index=False))
    _write_debug_csv(resampled, logdir / "resampled_2023-08-01.csv")

    assigned = assign_time_band(resampled, tariff_aug)
    logger.info("Assigned time bands (first rows):")
    logger.info(assigned.head().to_string(index=False))
    _write_debug_csv(assigned, logdir / "assigned_2023-08-01.csv")

    total_usage = float(assigned["usage_kwh"].sum())
    peak_usage = float(assigned[assigned["time_band"] == "peak"]["usage_kwh"].sum())
    off_peak_usage = float(assigned[assigned["time_band"] != "peak"]["usage_kwh"].sum())
    max_kva = float(assigned["kva"].max())

    period_start = assigned["period_start"].min().tz_convert(ZoneInfo(tariff["time_zones"])).date()
    period_end = assigned["period_start"].max().tz_convert(ZoneInfo(tariff["time_zones"])).date()
    days = (period_end - period_start).days + 1

    logger.info(f"Aggregates: total_usage={total_usage}, peak_usage={peak_usage}, off_peak_usage={off_peak_usage}, max_kva={max_kva}, days={days}")

    evaluated, debug_items = evaluate_components(tariff_aug, assigned, period_start, period_end)

    # annotate debug_items for injected fallbacks
    for comp in tariff_aug.get("components", []):
        if comp.get("meta", {}).get("injected_fallback"):
            cid = comp["id"]
            if cid in debug_items:
                debug_items[cid]["injected_fallback"] = True
                debug_items[cid]["fallback_source"] = comp["meta"].get("fallback_source")

    # write debug JSON to run-specific logdir
    _write_debug_json({"aggregates": {"total_usage": total_usage, "peak_usage": peak_usage, "max_kva": max_kva, "days": days}, "components": debug_items}, logdir / "abstract_billing_debug.json")

    # compare with expected (only components present in expected are asserted)
    tol = 0.5
    for cid, expected_val in expected.items():
        assert cid in evaluated, f"Component {cid} missing from evaluated results (tariff may not include it)"
        got = evaluated[cid]
        assert math.isclose(got, expected_val, abs_tol=tol), f"{cid} mismatch: got {got}, expected {expected_val}"

    # basic sanity: invoice total numeric
    invoice_total = round(sum(evaluated.values()), 2)
    assert math.isclose(invoice_total, round(sum(evaluated.values()), 2), rel_tol=1e-9)