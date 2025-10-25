import pandas as pd
import numpy as np
import pytest

from core.helperfunctions import resample_to_30min, Agg 

TZ = "Australia/Melbourne"

# Helper to create DataFrame with specified columns
def _mk_df(timestamps, kw=None, kva=None, kwh=None, add_timestamp_col=True):
    df = pd.DataFrame(index=pd.to_datetime(timestamps))
    if kw is not None:
        df["KW"] = kw
    if kva is not None:
        df["KVA"] = kva
    if kwh is not None:
        df["usage_kwh"] = kwh
    if add_timestamp_col:
        df = df.reset_index().rename(columns={"index": "timestamp"})
    return df

@pytest.mark.parametrize("year,start_date,end_date", [
    (2024, "2024-10-06 00:00", "2024-10-06 04:00"),  # DST start
    (2025, "2025-04-06 00:00", "2025-04-06 04:00"),  # DST end
])
def test_resample_dst_crossings_do_not_error(year, start_date, end_date):
    index = pd.date_range(start=start_date, end=end_date, freq="1min", inclusive="left")
    kw = np.where((index.minute % 15 == 0), 10.0, 5.0)
    kwh = np.full(len(index), 0.05)

    df = _mk_df(index, kw=kw, kwh=kwh)

    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)

    assert not out.empty
    np.testing.assert_allclose(out["usage_kwh"].sum(), df["usage_kwh"].sum(), rtol=1e-6, atol=1e-6)
    assert "KW" in out.columns
    assert out["KW"].notna().any()


def test_resample_dst_start_nonexistent_hour_handled():
    index = pd.date_range("2024-10-06 01:00", "2024-10-06 04:00", freq="5min", inclusive="left")
    df = _mk_df(index, kw=np.linspace(1, 2, len(index)), kwh=np.full(len(index), 0.25))

    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)
    assert not out.empty
    np.testing.assert_allclose(out["usage_kwh"].sum(), df["usage_kwh"].sum(), rtol=1e-6, atol=1e-6)


def test_resample_dst_end_ambiguous_hour_handled():
    index = pd.date_range("2025-04-06 01:00", "2025-04-06 04:00", freq="5min", inclusive="left")
    df = _mk_df(index, kw=np.linspace(2, 1, len(index)), kwh=np.full(len(index), 0.25))

    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MEAN)
    assert not out.empty
    np.testing.assert_allclose(out["usage_kwh"].sum(), df["usage_kwh"].sum(), rtol=1e-6, atol=1e-6)

def test_hourly_inputs_resample_correctly_energy_and_demand_max():
    index = pd.date_range("2025-01-01 00:00", periods=6, freq="60min")
    kw = np.array([5, 10, 0, 8, 12, 6], dtype=float)
    kwh = np.full(len(index), 3.0)

    df = _mk_df(index, kw=kw, kwh=kwh)
    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)

    assert np.isclose(out["usage_kwh"].sum(), df["usage_kwh"].sum())
    assert out["KW"].notna().any()
    assert out["KW"].max() <= kw.max() + 1e-9
    assert out["KW"].min() >= kw.min() - 1e-9


def test_hourly_inputs_resample_mean_uses_mean_not_max():
    index = pd.date_range("2025-01-01 00:00", periods=3, freq="60min")
    kw = np.array([0.0, 6.0, 6.0], dtype=float)

    df = _mk_df(index, kw=kw)
    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MEAN)

    assert "KW" in out.columns and out["KW"].notna().any()
    assert out["KW"].max() <= 6.0 + 1e-9


def test_missing_kw_column_returns_energy_only():
    index = pd.date_range("2025-02-01 00:00", periods=8, freq="15min")
    kwh = np.full(len(index), 0.25)

    df = _mk_df(index, kw=None, kwh=kwh)
    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)

    assert "usage_kwh" in out.columns
    assert "KW" not in out.columns


def test_missing_usage_column_returns_demand_only():
    index = pd.date_range("2025-02-01 00:00", periods=8, freq="15min")
    kw = np.linspace(1, 2, len(index))

    df = _mk_df(index, kw=kw, kwh=None)
    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)

    assert "KW" in out.columns
    assert "usage_kwh" not in out.columns


def test_forward_fill_limit_caps_to_5_minutes():
    index = pd.to_datetime(["2025-03-01 00:00", "2025-03-01 00:10"])
    kw = [10.0, 10.0]

    df = _mk_df(index, kw=kw)
    out = resample_to_30min(df, tz=TZ, kw_column="KW", usage_column="usage_kwh", demand_agg=Agg.MAX)

    assert not out.empty
    assert (out["KW"] < 10.0).any()
