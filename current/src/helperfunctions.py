import pandas as pd
from enum import Enum
from typing import Optional, List, Dict, Tuple
from pytz import AmbiguousTimeError
from datetime import time

######################################## Constants ########################################
class Agg(str, Enum):
    MAX = "max"
    MEAN = "mean"

######################################## Helper Functions ########################################

def _ensure_tz_safe(df: pd.DataFrame, tz: str) -> pd.DataFrame:
    """
    Ensures the DataFrame index is timezone-aware using the specified `tz`.
    Handles ambiguous and nonexistent times due to daylight saving transitions.
    """
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("DataFrame index must be a DatetimeIndex (or provide timestamp_column).")

    if df.index.tz is None:
        try:
            df.index = df.index.tz_localize(tz, ambiguous="infer", nonexistent="shift_forward")
        except AmbiguousTimeError:
            df.index = df.index.tz_localize(tz, ambiguous=False, nonexistent="shift_forward")
    elif str(df.index.tz) != tz:
        df.index = df.index.tz_convert(tz)

    return df

######################################## Resampling to 30-minute intervals ########################################
def resample_to_30min(
    df: pd.DataFrame,
    tz: str = "Australia/Melbourne",
    kw_column: str = "KW",
    usage_column: str = "usage_kwh",
    demand_agg: Agg = Agg.MAX,
    timestamp_column: str = "timestamp"
) -> pd.DataFrame:
    """
    Resamples raw meter data into standard 30-minute intervals.

    - Energy (usage_kwh): summed over each 30-min period.
    - Demand (KW): smoothed with a rolling 30-min mean, then aggregated using MAX or MEAN.
    - Handles daylight saving transitions safely via timezone localisation.
    """
    df = df.copy()

    if not isinstance(df.index, pd.DatetimeIndex):
        if timestamp_column not in df.columns:
            raise ValueError(f"Missing timestamp column: '{timestamp_column}'")
        df[timestamp_column] = pd.to_datetime(df[timestamp_column], errors="coerce")
        df.set_index(timestamp_column, inplace=True)

    df = _ensure_tz_safe(df, tz)

    parts = []

    # Resample energy usage
    if usage_column in df.columns:
        usage_30min = df[[usage_column]].resample("30min").sum()
        parts.append(usage_30min)

    # Resample demand (KW)
    if kw_column in df.columns:
        # Resample to 1-min intervals using mean
        kw_1min = df[[kw_column]].resample("1min").mean()

        # Reindex to ensure continuous 1-min intervals
        start = kw_1min.index.min().floor("min")
        end = kw_1min.index.max().ceil("30min")
        minute_range = pd.date_range(start=start, end=end, freq="1min", tz=kw_1min.index.tz)
        kw_1min = kw_1min.reindex(minute_range)

        # Fill short gaps (up to 5 mins) and zero-fill the rest
        kw_filled = kw_1min.ffill(limit=5).fillna(0.0)

        # Smooth with rolling 30-min mean
        kw_smoothed = kw_filled.rolling("30min", min_periods=1).mean()

        # Aggregate into 30-min bins
        if demand_agg == Agg.MAX:
            demand_30 = kw_smoothed.resample("30min").max()
        elif demand_agg == Agg.MEAN:
            demand_30 = kw_smoothed.resample("30min").mean()
        else:
            raise ValueError(f"Invalid value for demand_agg: '{demand_agg}'")

        demand_30.columns = [kw_column]
        parts.append(demand_30)

    if not parts:
        return pd.DataFrame(index=df.index)

    result = parts[0]
    for part in parts[1:]:
        result = result.join(part, how="outer")

    result.sort_index(inplace=True)
    result.dropna(how="all", inplace=True)
    return result

######################################## Incentive KVA Calculation ########################################
def get_incentive_kva(
    df: pd.DataFrame,
    window_minutes: int = 30,
    kva_column: str = "KVA",
    demand_agg: Agg = Agg.MAX
) -> float:
    """
    Calculates incentive KVA demand for billing purposes.

    - Smooths KVA data using a rolling mean over a configurable time window.
    - Resamples to 1-minute, fills short gaps, zero-fills the rest.
    - Aggregates into 30-minute bins, then returns MAX or MEAN of those bins.
    """
    if kva_column not in df.columns:
        raise ValueError(f"Missing required column: {kva_column}")
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError("The data frame must have a tz-aware DatetimeIndex.")

    kva_1min = df[[kva_column]].resample("1min").mean().ffill(limit=5).fillna(0.0)

    window_str = f"{window_minutes}min"
    rolling_avg = kva_1min.rolling(window_str, min_periods=1).mean()

    resampled = rolling_avg.resample("30min")
    agg_30 = resampled.max() if demand_agg == Agg.MAX else resampled.mean()

    series = agg_30.iloc[:, 0]
    return float(series.max()) if demand_agg == Agg.MAX else float(series.mean()) if not series.empty else 0.0

######################################## Time Band Assignment ########################################

import pandas as pd

def assign_time_band(df: pd.DataFrame, tz: str = "Australia/Melbourne") -> pd.DataFrame:
    """
    Tags each row with a 'time_band' (Peak, Shoulder, Off-Peak) based on
    local time rules for summer (Dec-Feb) + winter (Mar-Nov) and weekday/weekend.
    """
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("DatetimeIndex required.")

    # Ensure timezone-aware index
    index = (df.index.tz_localize(tz, ambiguous="infer", nonexistent="shift_forward")
             if df.index.tz is None else df.index.tz_convert(tz))

    result = df.copy()
    result.index = index
    result["time_band"] = "Off-Peak"

    # Time features
    is_weekday = index.dayofweek < 5
    hour = index.hour

    # Seasonal flags
    is_summer = (index.month == 12) | (index.month <= 2)
    is_winter = ~is_summer

    # Seasonal time bands
    summer_peak = is_summer & is_weekday & (hour >= 15) & (hour < 21)
    summer_shoulder = is_summer & is_weekday & (
        ((hour >= 7) & (hour < 15)) | ((hour >= 21) & (hour < 22))
    )

    winter_peak = is_winter & is_weekday & (
        ((hour >= 7) & (hour < 10)) | ((hour >= 17) & (hour < 20))
    )
    winter_shoulder = is_winter & is_weekday & (
        ((hour >= 10) & (hour < 17)) | ((hour >= 20) & (hour < 22))
    )

    # Apply time bands
    result.loc[summer_peak, "time_band"] = "Peak"
    result.loc[summer_shoulder, "time_band"] = "Shoulder"
    result.loc[winter_peak, "time_band"] = "Peak"
    result.loc[winter_shoulder, "time_band"] = "Shoulder"

    return result

