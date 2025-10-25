import pandas as pd
import numpy as np
import pytest

from core.helperfunctions import get_incentive_kva, Agg 

TZ = "Australia/Melbourne"


def _mk_kva_df(ts, kva):
    index = pd.to_datetime(ts).tz_localize(TZ)
    return pd.DataFrame({"KVA": kva}, index=index)


def test_incentive_kva_max_over_rolling_mean():
    index = pd.date_range("2025-01-01 00:00", periods=60, freq="1min", tz=TZ)
    kva = np.zeros(len(index))
    kva[20:30] = 8.0  # 10 minutes at 8.0
    df = pd.DataFrame({"KVA": kva}, index=index)
    val = get_incentive_kva(df, window_minutes=30, kva_column="KVA", demand_agg=Agg.MAX)
    assert 0 < val <= 8.0


def test_incentive_kva_mean_over_rolling_mean():
    index = pd.date_range("2025-01-01 00:00", periods=60, freq="1min", tz=TZ)
    kva = np.linspace(0.0, 6.0, len(index))
    df = pd.DataFrame({"KVA": kva}, index=index)
    val = get_incentive_kva(df, window_minutes=30, kva_column="KVA", demand_agg=Agg.MEAN)
    assert 0 < val < 6.0


def test_incentive_kva_requires_tzaware_index():
    index = pd.date_range("2025-01-01 00:00", periods=10, freq="1min")  # naive
    df = pd.DataFrame({"KVA": np.ones(len(index))}, index=index)
    with pytest.raises(ValueError):
        get_incentive_kva(df)


def test_incentive_kva_missing_column_raises():
    index = pd.date_range("2025-01-01 00:00", periods=10, freq="1min", tz=TZ)
    df = pd.DataFrame({"KW": np.ones(len(index))}, index=index)
    with pytest.raises(ValueError):
        get_incentive_kva(df, kva_column="KVA")
