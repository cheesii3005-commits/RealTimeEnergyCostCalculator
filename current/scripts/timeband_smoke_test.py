# current/scripts/timeband_smoke_test.py
from zoneinfo import ZoneInfo
from datetime import datetime
import json
import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# import your assign_band function path; adjust if needed
from src.core.services.timeband import assign_band

# load tariff canonical JSON from DB or file (adjust path if needed)
# quick load from same canonical used by your script:
import sqlite3, sys
# Instead, read tariff file you uploaded earlier:
tfile = os.path.join(os.path.dirname(__file__), '..', 'tariffs', 'shell-united-energy-2024-04-01.json')
tfile = os.path.abspath(tfile)
try:
    canonical = json.load(open(tfile))
except Exception:
    # fallback: if file not present, create a minimal sample from your system
    canonical = {'time_bands': []}

LOCAL_TZ = ZoneInfo("Australia/Melbourne")

def print_case(iso):
    # parse ISO with offset
    dt = datetime.fromisoformat(iso)
    local_naive = dt.astimezone(LOCAL_TZ).replace(tzinfo=None) if dt.tzinfo is not None else dt
    band = assign_band(local_naive, canonical)
    print(f"{iso} -> local_naive={local_naive} band={band}")

cases = [
    "2023-01-08T00:00:00+10:00",
    "2023-01-08T00:00:00+11:00",
    "2023-01-08T06:59:00+11:00",  # just before peak
    "2023-01-08T07:00:00+11:00",  # boundary
    "2023-01-08T07:00:00+10:00",  # same literal but different offset
    "2023-01-08T12:00:00+11:00",
    "2023-01-08T22:00:00+11:00"
]

print("LOCAL_TZ:", LOCAL_TZ)
print("TIME BANDS COUNT:", len(canonical.get("time_bands", [])))
for c in cases:
    print_case(c)
