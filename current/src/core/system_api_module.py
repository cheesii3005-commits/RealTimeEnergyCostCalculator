import pandas as pd
from typing import Dict, Any
from helperfunctions import resample_to_30min, get_incentive_kva, assign_time_band, Agg


def process_period(nmi: str, start: str, end: str, tariff: str) -> Dict[str, Any]:
    idx = pd.date_range(start, end, freq="30min", tz="Australia/Melbourne")
    df = pd.DataFrame({
        "timestamp": idx,
        "usage_kwh": 1.0,   # pretend each interval = 1 kWh
        "KW": 2.0,          # flat demand
        "KVA": 2.2,         # flat apparent power
    }).set_index("timestamp")

    # Resample to 30-min intervals
    df_resampled = resample_to_30min(df, tz="Australia/Melbourne",
                                     kw_column="KW",
                                     usage_column="usage_kwh",
                                     demand_agg=Agg.MAX)

   # Assign time bands
    df_banded = assign_time_band(df_resampled, tz="Australia/Melbourne")

    # Calculate incentive KVA
    incentive_kva = get_incentive_kva(df, window_minutes=30,
                                  kva_column="KVA", demand_agg=Agg.MAX)


    # Prepare output
    context_json = {
        "nmi": nmi,
        "tariff": tariff,
        "period_start": start,
        "period_end": end,
        "intervals": len(df_banded),
    }

    # Summarise results
    result_json = {
        "total_usage_kwh": float(df_banded["usage_kwh"].sum()) if "usage_kwh" in df_banded else 0.0,
        "max_kw_demand": float(df_banded["KW"].max()) if "KW" in df_banded else 0.0,
        "incentive_kva": incentive_kva,
        "bands_breakdown": df_banded["time_band"].value_counts().to_dict(),
    }

    # Return combined results
    return {
        "context_json": context_json,
        "result_json": result_json,
    }
