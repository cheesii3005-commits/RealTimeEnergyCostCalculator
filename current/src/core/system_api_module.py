# core/system_api_module.py
import pandas as pd
from pandas import Timestamp
from typing import Any, Dict, Callable, Optional

from ..core.helperfunctions import resample_to_30min, Agg, get_incentive_kva, assign_time_band as helper_assign_time_band

TZ = "Australia/Melbourne"

def _to_tz_aware(ts_like: Any, tz: str = TZ) -> pd.Timestamp:
    ts = pd.to_datetime(ts_like)

    # already tz-aware
    if ts.tzinfo is not None:
        return ts.tz_convert(tz)

    last_exc = None

    # Try a few localization argument combinations to be robust across pandas versions
    attempts = [
        {"ambiguous": "infer", "nonexistent": "shift_forward"},
        {"ambiguous": False,   "nonexistent": "shift_forward"},
        {"ambiguous": "NaT",   "nonexistent": "shift_forward"},
        {},  # plain tz_localize(tz)
    ]

    for opts in attempts:
        try:
            if opts:
                return ts.tz_localize(tz, **opts)
            else:
                return ts.tz_localize(tz)
        except Exception as e:
            last_exc = e
            continue

    # nothing worked — re-raise final exception
    raise last_exc

def _resolve_assign_time_band() -> Callable:
    """
    Try to obtain a time-band assignment function.

    Order of preference:
    1. core.services.timeband.assign_time_band
    2. core.services.timeband.assign_band (if it exists)
    3. fallback to helper_assign_time_band from core.helperfunctions (shim)
    """
    try:
        # import lazily to avoid hard import-time failures during test collection
        from ..core.services import timeband as tb  # type: ignore
        if hasattr(tb, "assign_time_band"):
            return getattr(tb, "assign_time_band")
        if hasattr(tb, "assign_band"):
            return getattr(tb, "assign_band")
    except Exception:
        # ignore import errors and fall back to shim
        pass

    # fallback shim exported from helperfunctions (should exist)
    return helper_assign_time_band

def process_period(nmi: str, start: str, end: str, tariff: str) -> Dict[str, Any]:
    """
    Build a demo synthetic period, resample to canonical 30-min buckets,
    assign time-bands, and compute summary metrics.
    """

    # get tz-aware endpoints
    start_ts = _to_tz_aware(start)
    end_ts = _to_tz_aware(end)

    # build an index covering [start, end) in 30min intervals
    idx = pd.date_range(start=start_ts, end=end_ts, freq="30min", tz=TZ, inclusive="both")

    df = pd.DataFrame({
        "timestamp": idx,
        "usage_kwh": 1.0,  
        "KW": 2.0,
        "KVA": 2.2,
    }).set_index("timestamp")

    # canonical resample (handles DST and missing data)
    df_resampled = resample_to_30min(
        df,
        tz=TZ,
        kw_column="KW",
        usage_column="usage_kwh",
        demand_agg=Agg.MAX
    )

    df_resampled = df_resampled.loc[start_ts:end_ts]

    assign_func = _resolve_assign_time_band()
    
    df_banded = None
    
    try:
        df_banded = assign_func(df_resampled, tz=TZ)  # preferred
    except TypeError:
        try:
            df_banded = assign_func(df_resampled)
        except Exception:
             # df_banded remains None, and the code falls through to the helper shim.
             pass 

    if isinstance(df_banded, pd.DataFrame):
        if "band" in df_banded.columns and "time_band" not in df_banded.columns:
            df_banded = df_banded.rename(columns={"band": "time_band"})
    else:
        # defensive: fall back to helper shim if resolved function misbehaves (this is the key)
        df_banded = helper_assign_time_band(df_resampled, tz=TZ)

    incentive_kva = get_incentive_kva(df, window_minutes=30, kva_column="KVA", demand_agg=Agg.MAX)

    intervals = len(df_banded)

    context_json = {
        "nmi": nmi,
        "tariff": tariff,
        "period_start": start,
        "period_end": end,
        "intervals": intervals,
    }

    result_json = {
        "total_usage_kwh": float(df_banded["usage_kwh"].sum()) if "usage_kwh" in df_banded else 0.0,
        "max_kw_demand": float(df_banded["KW"].max()) if "KW" in df_banded else 0.0,
        "incentive_kva": incentive_kva,
        "bands_breakdown": df_banded["time_band"].value_counts().to_dict() if "time_band" in df_banded else {},
    }

    return {"context_json": context_json, "result_json": result_json}
