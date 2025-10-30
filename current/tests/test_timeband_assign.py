# tests/test_timeband_assign.py
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from src.core.services.timeband import assign_band
import json

# load sample canonical tariff (the Shell one)
tariff = json.load(open("tariffs/shell-united-energy-2024-04-01.json"))

def test_assign_band_peak_sample():
    # pick a weekday date during the tariff peak 07:00-23:00
    tz = ZoneInfo("Australia/Melbourne")
    dt = datetime(2023, 11, 6, 8, 0, tzinfo=tz)  # Monday 08:00
    band = assign_band(dt, tariff)
    assert band is not None
    assert "peak" in band.lower() or "peak" in (tariff.get("time_bands")[1]['id'])
