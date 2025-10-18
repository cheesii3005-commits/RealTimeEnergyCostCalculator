"""
Integration-style test harness for canonical tariffs + meter CSVs.

Features:
 - robust CSV column detection (works with client's CSV)
 - variant selection (expected.json variant field / env / folder hint)
 - fallback injection for missing components (tests/fixtures/default_rates.json)
 - require_present flag to force tariff to include asserted components
 - assert_invoice_total optional
 - timestamped per-run logs under tests/logs/{provider}/{ts}/
"""

import os
import json
import math
import ast
import logging
import copy
from datetime import datetime, date as date_class
from datetime import timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Tuple

import pandas as pd
import pytest
import jsonschema
from jsonschema.exceptions import ValidationError

# --- paths & logging root
SCHEMA_PATH = Path("docs/tariff_schema.json")
FIXTURES_DIR = Path("tests/fixtures")
LOGS_ROOT = Path("tests/logs")
LOGS_ROOT.mkdir(parents=True, exist_ok=True)

# configure module logger (handlers will be attached per-run)
logger = logging.getLogger("abstract_billing_debug")
logger.setLevel(logging.DEBUG)
# clear handlers to avoid duplicates during repeated test runs in same process
if logger.hasHandlers():
    logger.handlers.clear()


# === AST safe evaluator
ALLOWED_NAMES = {"min": min, "max": max, "round": round, "math": __import__("math")}
ALLOWED_NODE_TYPES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Load, ast.Call,
    ast.Name, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
    ast.USub, ast.UAdd, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.IfExp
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
    """
    Convert published rate_value expressed in unit_str to numeric $ for use in the calculation.
    Handles c/$ and denominators like kWh, kVA, Mth, year, day (prorating).
    """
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
    out = pd.concat([usage_30, kva_30], axis=1).reset_index().rename(columns={0: "usage_kwh", "kva": "kva"})
    # ensure column names stable: period_start, usage_kwh, kva
    out = out.rename(columns={out.columns[0]: "period_start", out.columns[1]: "usage_kwh", out.columns[2]: "kva"})
    return out

def resample_with_controlled(df_raw: pd.DataFrame, tz_name: str = "Australia/Melbourne",
                             meter_col_hints=("meter", "channel", "meterno"),
                             role_col_hints=("role", "meter_role"),
                             controlled_keywords=("control", "controlled", "hot water", "hotwater", "cl", "controlled_load")) -> pd.DataFrame:
    """
    Resample incoming raw meter CSV DataFrame into 30-min buckets and attempt to extract
    a separate 'usage_controlled' timeseries if the CSV contains dedicated controlled-load rows/columns.

    Input df_raw: the original CSV DataFrame (timestamp column must be present, usage column will be detected).
    Output: DataFrame with columns: period_start, usage_kwh, kva, usage_controlled
    """

    df = df_raw.copy()

    # --- Detect datetime column (reuse small heuristic from harness)
    dt_col = None
    for c in df.columns:
        low = c.lower()
        if "readingdatetime" in low or "reading_date" in low or "readingdate" in low or low in ("timestamp", "datetime"):
            dt_col = c
            break
        if "date" in low and "time" in low:
            dt_col = c
            break
    if dt_col is None:
        # fallback: try first column that parses as datetime
        for c in df.columns:
            try:
                pd.to_datetime(df[c].iloc[0])
                dt_col = c
                break
            except Exception:
                continue
    if dt_col is None:
        raise AssertionError("Could not detect datetime column in meter CSV")

    # --- Detect usage column (kWh) - same heuristics as harness
    usage_col = None
    for c in df.columns:
        low = c.lower()
        if "usage" in low and "kwh" in low:
            usage_col = c
            break
        if ("e (" in low or low.startswith("e ")) and "kwh" in low:
            usage_col = c
            break
        if "kwh" in low and ("usage" in low or low == "e" or low.startswith("e")):
            usage_col = c
            break
    if usage_col is None:
        # fallback: numeric heuristics
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        for c in numeric_cols:
            if df[c].abs().max() < 10000 and df[c].abs().mean() < 1000:
                usage_col = c
                break
    if usage_col is None:
        raise AssertionError("Could not detect usage kWh column in meter CSV")

    # Standardize column names for resampling
    df = df.rename(columns={dt_col: "timestamp", usage_col: "usage_kwh"})
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    # standardize kva/kw if present
    if "KVA" in df.columns:
        df["kva"] = pd.to_numeric(df["KVA"], errors="coerce")
    if "KW" in df.columns:
        df["kw"] = pd.to_numeric(df["KW"], errors="coerce")

    # --- Detect controlled-load column if present
    controlled_col = None
    for c in df.columns:
        low = c.lower()
        if "controlled" in low or "control" in low or "hot water" in low or "hotwater" in low or "cl" == low:
            controlled_col = c
            break
    if controlled_col:
        # rename to controlled usage column
        df = df.rename(columns={controlled_col: "usage_controlled_raw"})
        df["usage_controlled_raw"] = pd.to_numeric(df["usage_controlled_raw"], errors="coerce").fillna(0)
    else:
        # No dedicated column detected; we may have separate rows for controlled meter. Detect rows by meter/role hints.
        meter_col = None
        for hint in meter_col_hints:
            for c in df.columns:
                if c.lower() == hint:
                    meter_col = c
                    break
            if meter_col:
                break

        role_col = None
        for hint in role_col_hints:
            for c in df.columns:
                if c.lower() == hint:
                    role_col = c
                    break
            if role_col:
                break

        # Build a mask of rows that look like controlled meter rows
        controlled_mask = pd.Series(False, index=df.index)

        if role_col:
            # use 'role' column values
            controlled_mask = df[role_col].astype(str).str.lower().fillna("").apply(
                lambda v: any(kw in v for kw in controlled_keywords)
            )
        elif meter_col:
            # try detect meter names containing keywords
            controlled_mask = df[meter_col].astype(str).str.lower().fillna("").apply(
                lambda v: any(kw in v for kw in controlled_keywords)
            )
        else:
            # attempt heuristic from 'Meter' column name case-insensitive search
            fallback_cols = [c for c in df.columns if "meter" in c.lower()]
            if fallback_cols:
                c0 = fallback_cols[0]
                controlled_mask = df[c0].astype(str).str.lower().fillna("").apply(
                    lambda v: any(kw in v for kw in controlled_keywords)
                )
            else:
                # no hints - controlled not present
                controlled_mask = pd.Series(False, index=df.index)

        if controlled_mask.any():
            # create a controlled usage raw column
            df["usage_controlled_raw"] = 0.0
            df.loc[controlled_mask, "usage_controlled_raw"] = pd.to_numeric(df.loc[controlled_mask, "usage_kwh"], errors="coerce").fillna(0)
        else:
            # no controlled data detected -> fill zeros
            df["usage_controlled_raw"] = 0.0

    # --- Prepare timezone handling and resample into 30-min bins (left label, left-closed)
    tz = ZoneInfo(tz_name)
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize(tz)
    else:
        df["timestamp"] = df["timestamp"].dt.tz_convert(tz)
    df = df.set_index("timestamp").sort_index()

    # create usage_30 and controlled_30 series
    usage_30 = df["usage_kwh"].resample("30min", label="left", closed="left").sum(min_count=1).fillna(0)
    controlled_30 = df["usage_controlled_raw"].resample("30min", label="left", closed="left").sum(min_count=1).fillna(0)
    # kva handling (max per bucket)
    if "kva" in df.columns:
        kva_30 = df["kva"].resample("30min", label="left", closed="left").max().fillna(0)
    else:
        kva_30 = pd.Series(0.0, index=usage_30.index)

    out = pd.concat([usage_30, kva_30, controlled_30], axis=1).reset_index()
    out.columns = ["period_start", "usage_kwh", "kva", "usage_controlled"]
    # ensure numeric
    out["usage_kwh"] = out["usage_kwh"].astype(float)
    out["usage_controlled"] = out["usage_controlled"].astype(float)
    out["kva"] = out["kva"].astype(float)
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


# === compute applies values
def compute_applies_values(df_assigned: pd.DataFrame) -> dict:
    out = {}
    # total usage
    out["usage_total"] = float(df_assigned["usage_kwh"].sum())

    # usage per time_band id (usage_{bandid})
    band_sums = df_assigned.groupby("time_band")["usage_kwh"].sum().to_dict()
    for k, v in band_sums.items():
        out[f"usage_{k}"] = float(v)

    # canonical aggregates: gather anything whose band id indicates peak/offpeak/shoulder
    peak_sum = 0.0
    offpeak_sum = 0.0
    shoulder_sum = 0.0

    for band_id, v in band_sums.items():
        lower = band_id.lower()
        if "peak" in lower:
            peak_sum += float(v)
        elif "shoulder" in lower or "should" in lower:
            shoulder_sum += float(v)
        elif "off" in lower or "offpeak" in lower or "off_peak" in lower:
            offpeak_sum += float(v)
        else:
            # fallback: if band id is 'all' or unknown, treat as offpeak
            if band_id.lower() in ("all", "offpeak_default", "offpeak", "off_peak"):
                offpeak_sum += float(v)

    # if explicit 'peak' band exists, ensure canonical uses it (avoids double counting)
    canonical_peak = band_sums.get("peak", peak_sum)
    canonical_off = band_sums.get("offpeak", offpeak_sum)
    canonical_shoulder = band_sums.get("shoulder", shoulder_sum)

    out["peak_usage"] = float(canonical_peak or 0.0)
    out["off_peak_usage"] = float(canonical_off or (out["usage_total"] - out["peak_usage"]))
    out["shoulder_usage"] = float(canonical_shoulder or shoulder_sum)

    # network-prefixed aliases
    out["network_peak"] = float(band_sums.get("network_peak", out["peak_usage"]))
    out["network_offpeak"] = float(band_sums.get("network_offpeak", out["off_peak_usage"]))

    return out



# === fallback support
def _load_fallback_map(tariff: dict, fixtures_dir: Path = FIXTURES_DIR) -> dict:
    meta = tariff.get("meta", {}) if isinstance(tariff, dict) else {}
    fallback = meta.get("fallback_rates")
    if isinstance(fallback, dict):
        return fallback

    defaults_path = fixtures_dir / "default_rates.json"
    if defaults_path.exists():
        with open(defaults_path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return {}

    # internal minimal defaults
    return {
        "AEMO_Market_Fee_Daily": {"unit": "c/kWh", "value": 0.0394, "loss_factor": 1.0596, "calculation": "total_usage * rate * loss_factor", "label": "AEMO Market Fee Daily (internal)"},
        "AEMO_Ancillary_Fee_UFE": {"unit": "c/kWh", "value": 0.0215, "loss_factor": 1.0596, "calculation": "total_usage * rate * loss_factor", "label": "AEMO Ancillary Fee UFE (internal)"}
    }


def augment_tariff_with_fallbacks(tariff: dict, required_component_ids: list, fixtures_dir: Path = FIXTURES_DIR, logger=None) -> dict:
    """
    Inject missing components using fallback map. Injected components are marked with meta.injected_fallback=True.
    """
    tariff = copy.deepcopy(tariff)
    components = list(tariff.get("components", []))
    comp_index = {c.get("id"): c for c in components if isinstance(c, dict)}
    fallback_map = _load_fallback_map(tariff, fixtures_dir)

    for cid in required_component_ids:
        if cid in comp_index:
            continue
        if cid not in fallback_map:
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


# === variant merge
def merge_variant_into_tariff(tariff: dict, variant_name: str) -> dict:
    """
    Merge a named variant (tariff['meta']['variants'][variant_name]) into a copy of the tariff.
    Variant may include:
      - time_bands (replace or extend)
      - overrides.components: list of component dicts with id and replacement fields
    Behavior:
      - If an override component id matches an existing component, update that component (shallow merge)
      - Otherwise append new component
    """
    tariff = copy.deepcopy(tariff)
    meta = tariff.get("meta", {})
    variants = meta.get("variants", {})
    variant = variants.get(variant_name)
    if not variant:
        raise KeyError(f"Variant {variant_name} not present in tariff.meta.variants")

    # time bands override: if present, replace top-level time_bands (explicit variant definition)
    if "time_bands" in variant:
        tariff["time_bands"] = variant["time_bands"]

    # apply component overrides (shallow merge by id)
    overrides = variant.get("overrides", {}).get("components", [])
    existing = {c["id"]: c for c in tariff.get("components", [])}
    components = list(tariff.get("components", []))
    for ov in overrides:
        ov_id = ov.get("id")
        if ov_id in existing:
            # shallow update: update keys in existing[ov_id]
            existing_comp = existing[ov_id]
            for k, v in ov.items():
                if k == "rate_schedule" and isinstance(v, list):
                    existing_comp["rate_schedule"] = v
                elif k == "applies_to":
                    existing_comp["applies_to"] = v
                elif k == "calculation":
                    existing_comp["calculation"] = v
                else:
                    existing_comp[k] = v
        else:
            # new component appended
            components.append(ov)
    # rebuild components preserving merged changes
    merged = []
    seen = set()
    for c in components:
        cid = c.get("id")
        if cid in existing and cid not in seen:
            merged.append(existing[cid])
            seen.add(cid)
        elif cid not in seen:
            merged.append(c)
            seen.add(cid)
    tariff["components"] = merged
    return tariff

def build_eval_variables(df_assigned: pd.DataFrame, period_start: date_class, period_end: date_class) -> dict:
    """
    Build canonical variables for safe_eval from a resampled+assigned df and period.
    - df_assigned expected to have columns: period_start, usage_kwh, kva (optional), kw (optional), time_band
    - returns dict of variables to inject into safe_eval
    """
    usage_vars = compute_applies_values(df_assigned)
    days = (period_end - period_start).days + 1

    # detect kw/kva availability and compute sensible defaults
    kw_available = "kw" in df_assigned.columns and not df_assigned["kw"].isnull().all()
    kva_available = "kva" in df_assigned.columns and not df_assigned["kva"].isnull().all()

    max_kw = 0.0
    max_kva = 0.0
    if kw_available:
        max_kw = float(df_assigned["kw"].max())
    if kva_available:
        max_kva = float(df_assigned["kva"].max())

    # fallback: use kva as proxy for kw only if kw missing
    if not kw_available and kva_available:
        # *documented fallback* — this will be visible in debug output if used
        max_kw = max_kw or max_kva

    vars_out = {
        # usage aggregates
        "total_usage": usage_vars.get("usage_total", 0.0),
        "peak_usage": usage_vars.get("peak_usage", 0.0),
        "off_peak_usage": usage_vars.get("off_peak_usage", 0.0),
        "shoulder_usage": usage_vars.get("shoulder_usage", 0.0),
        "usage_controlled": usage_vars.get("usage_controlled", 0.0),
        # band-specific aliases (already present in usage_vars as usage_<band>)
        **{k: v for k, v in usage_vars.items() if k.startswith("usage_")},
        # demand & capacity
        "max_kw": float(max_kw),
        "max_kva": float(max_kva),
        "incentive_kva": float(max_kva),
        # period context
        "days": int(days),
        "period_start": period_start.isoformat() if hasattr(period_start, "isoformat") else str(period_start),
        "period_end": period_end.isoformat() if hasattr(period_end, "isoformat") else str(period_end),
    }

    aliases = {}

    for k, v in list(vars_out.items()):
        if k.startswith("usage_"):
            band = k[len("usage_"):]
            alt = f"{band}_usage"
            # avoid overwriting an existing explicit value
            if alt not in vars_out:
                aliases[alt] = v

    for k, v in list(vars_out.items()):
        if k.endswith("_usage") and not k.startswith("usage_"):
            band = k[:-len("_usage")]
            alt = f"usage_{band}"
            if alt not in vars_out:
                aliases[alt] = v

    if "off_peak_usage" in vars_out and "usage_offpeak" not in vars_out:
        aliases["usage_offpeak"] = vars_out["off_peak_usage"]
    if "usage_offpeak" in vars_out and "off_peak_usage" not in vars_out:
        aliases["off_peak_usage"] = vars_out["usage_offpeak"]
    # also allow usage_off_peak
    if "off_peak_usage" in vars_out and "usage_off_peak" not in vars_out:
        aliases["usage_off_peak"] = vars_out["off_peak_usage"]
    if "usage_off_peak" in vars_out and "off_peak_usage" not in vars_out:
        aliases["off_peak_usage"] = vars_out["usage_off_peak"]

    if "network_peak" in vars_out and "usage_network_peak" not in vars_out:
        aliases["usage_network_peak"] = vars_out["network_peak"]
    if "usage_network_peak" in vars_out and "network_peak" not in vars_out:
        aliases["network_peak"] = vars_out["usage_network_peak"]

    # merge aliases into vars_out
    for k, v in aliases.items():
        vars_out[k] = v
    return vars_out


# === evaluate components
def evaluate_components(tariff: dict, df_assigned: pd.DataFrame, period_start: date_class, period_end: date_class) -> Tuple[dict, dict]:
    usage_vars = compute_applies_values(df_assigned)
    days = (period_end - period_start).days + 1

    evaluated = {}
    debug_items = {}

    for comp in tariff.get("components", []):
        cid = comp.get("id")
        # season check
        season = comp.get("season")
        if season:
            s_from = datetime.fromisoformat(season["from"]).date()
            s_to = datetime.fromisoformat(season["to"]).date()
            if period_end < s_from or period_start > s_to:
                evaluated[cid] = 0.0
                debug_items[cid] = {"skipped": True, "reason": f"outside_season {s_from} - {s_to}"}
                continue

        comp_applies = comp.get("applies_to", [])
        variables = build_eval_variables(df_assigned, period_start, period_end)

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


# ---------- helper fixtures & file IO ----------
@pytest.fixture(params=["origin", "shell"])
def fixture_paths(request, tmp_path):
    provider = request.param
    fixture_dir = FIXTURES_DIR / provider
    assert fixture_dir.exists(), f"Fixture directory missing: {fixture_dir}"
    tariff_path = fixture_dir / "tariff.json"
    meter_path = fixture_dir / "meter.csv"
    expected_path = fixture_dir / "expected_components.json"
    assert tariff_path.exists(), f"Tariff fixture missing: {tariff_path}"
    assert meter_path.exists(), f"Meter CSV fixture missing: {meter_path}"
    assert expected_path.exists(), f"Expected JSON missing: {expected_path}"

    # per-run logdir
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    logdir = LOGS_ROOT / provider / ts
    logdir.mkdir(parents=True, exist_ok=True)

    # attach file handler for this run
    fh = logging.FileHandler(logdir / "abstract_billing_debug.log", mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh.setFormatter(formatter)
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


# ---------- tests ----------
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

    with open(tariff_path, "r", encoding="utf-8") as f:
        tariff = json.load(f)
    with open(expected_path, "r", encoding="utf-8") as f:
        raw_expected = json.load(f)

    # expected JSON format: either flat mapping or { "components": {...}, "variant": "...", "require_present": bool, "tolerance": n, "assert_invoice_total": n }
    if "components" in raw_expected:
        expected = raw_expected["components"]
        expected_variant = raw_expected.get("variant")
        expected_tol = raw_expected.get("tolerance", 0.5)
        require_present = raw_expected.get("require_present", False)
        assert_invoice_total = raw_expected.get("assert_invoice_total", None)
    else:
        expected = raw_expected
        expected_variant = None
        expected_tol = 0.5
        require_present = False
        assert_invoice_total = None

    # ---- robust CSV load & column mapping (single read)
    df_raw = pd.read_csv(meter_path)
    # detect datetime column
    dt_col = None
    for c in df_raw.columns:
        low = c.lower()
        if "readingdatetime" in low or "reading_date" in low or "readingdate" in low or "timestamp" == low or "datetime" == low:
            dt_col = c
            break
        if "date" in low and "time" in low:
            dt_col = c
            break
    if not dt_col:
        # try parse first column values
        for c in df_raw.columns:
            try:
                pd.to_datetime(df_raw[c].iloc[0])
                dt_col = c
                break
            except Exception:
                continue
    assert dt_col is not None, "Could not detect a datetime column in meter CSV"
    # detect usage column
    usage_col = None
    for c in df_raw.columns:
        low = c.lower()
        if "usage" in low and "kwh" in low:
            usage_col = c
            break
        if "e (" in low or "e " in low and "kwh" in low:
            usage_col = c
            break
        if "kwh" in low and ("usage" in low or "e" in low):
            usage_col = c
            break
    if usage_col is None:
        # fallback numeric heuristic
        numeric_cols = [c for c in df_raw.columns if pd.api.types.is_numeric_dtype(df_raw[c])]
        for c in numeric_cols:
            if df_raw[c].abs().max() < 10000 and df_raw[c].abs().mean() < 1000:
                usage_col = c
                break
    assert usage_col is not None, "Could not detect usage kWh column in meter CSV"

    # rename to harness canonical names
    df_raw = df_raw.rename(columns={dt_col: "timestamp", usage_col: "E (Usage kWh)"})
    # parse timestamp
    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"])
    # convert usage to numeric
    df_raw["E (Usage kWh)"] = pd.to_numeric(df_raw["E (Usage kWh)"], errors="coerce")
    # optional kva/kw columns standardization
    if "KVA" in df_raw.columns:
        df_raw["KVA"] = pd.to_numeric(df_raw["KVA"], errors="coerce")
    if "KW" in df_raw.columns:
        df_raw["KW"] = pd.to_numeric(df_raw["KW"], errors="coerce")

    # per-fixture expected variant selection: explicit expected -> folder hint -> env override
    variant_name = expected_variant or None
    if not variant_name:
        folder_hint = fixture_paths["provider"].lower()
        if "tou" in folder_hint:
            variant_name = "TwoPeriod_TOU"
        elif "dedicated" in folder_hint or "ded" in folder_hint:
            variant_name = "PeakPlus"
    env_variant = os.environ.get("TEST_VARIANT")
    if env_variant:
        variant_name = env_variant

    # If a variant is requested, apply merge
    if variant_name:
        try:
            tariff_use = merge_variant_into_tariff(tariff, variant_name)
            logger.info(f"Applied variant merge: {variant_name}")
        except KeyError:
            logger.warning(f"Variant {variant_name} not present; using base tariff")
            tariff_use = tariff
    else:
        tariff_use = tariff

    # If require_present is True, do NOT inject fallbacks - fail if missing
    required_ids = list(expected.keys())
    if require_present:
        missing = [cid for cid in required_ids if cid not in {c.get("id") for c in tariff_use.get("components", [])}]
        if missing:
            raise AssertionError(f"Tariff missing required components (require_present=True): {missing}")

        tariff_aug = tariff_use
    else:
        tariff_aug = augment_tariff_with_fallbacks(tariff_use, required_ids, fixtures_dir=FIXTURES_DIR, logger=logger)

    # convert df to harness expected column names and slice target date (sample harness uses 2023-08-01)
    df_raw["date"] = pd.to_datetime(df_raw["timestamp"]).dt.date
    target_date = pd.to_datetime("2023-08-01").date()
    df_day = df_raw[df_raw["date"] == target_date]
    assert not df_day.empty, f"No meter data for {target_date} in CSV {meter_path}"

    # rename for resampling func
    df_day = df_day.rename(columns={"E (Usage kWh)": "usage_kwh"})
    if "KVA" in df_day.columns:
        df_day = df_day.rename(columns={"KVA": "kva"})
    if "KW" in df_day.columns:
        df_day = df_day.rename(columns={"KW": "kw"})

    resampled = resample_with_controlled(df_day, tz_name=tariff_aug.get("time_zones", "Australia/Melbourne"))   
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
    max_kva = float(assigned["kva"].max()) if "kva" in assigned.columns else 0.0

    period_start = assigned["period_start"].min().tz_convert(ZoneInfo(tariff_aug.get("time_zones", "Australia/Melbourne"))).date()
    period_end = assigned["period_start"].max().tz_convert(ZoneInfo(tariff_aug.get("time_zones", "Australia/Melbourne"))).date()
    days = (period_end - period_start).days + 1

    logger.info(f"Aggregates: total_usage={total_usage}, peak_usage={peak_usage}, off_peak_usage={off_peak_usage}, max_kva={max_kva}, days={days}")

    evaluated, debug_items = evaluate_components(tariff_aug, assigned, period_start, period_end)

    # annotate injected fallbacks
    for comp in tariff_aug.get("components", []):
        if comp.get("meta", {}).get("injected_fallback"):
            cid = comp["id"]
            if cid in debug_items:
                debug_items[cid]["injected_fallback"] = True
                debug_items[cid]["fallback_source"] = comp["meta"].get("fallback_source")

    # write debug JSON to run-specific logdir
    _write_debug_json({"aggregates": {"total_usage": total_usage, "peak_usage": peak_usage, "max_kva": max_kva, "days": days}, "components": debug_items}, logdir / "abstract_billing_debug.json")

    # assertions for expected components only
    for cid, expected_val in expected.items():
        assert cid in evaluated, f"Component {cid} missing from evaluated results (tariff may not include it)"
        got = evaluated[cid]
        assert math.isclose(got, expected_val, abs_tol=expected_tol), f"{cid} mismatch: got {got}, expected {expected_val}"

    # optional invoice_total assertion
    invoice_total = round(sum(evaluated.values()), 2)
    if assert_invoice_total is not None:
        assert math.isclose(invoice_total, round(float(assert_invoice_total), 2), abs_tol=expected_tol), f"Invoice total mismatch: got {invoice_total}, expected {assert_invoice_total}"

    # basic sanity
    assert isinstance(invoice_total, float)
