import json
from zoneinfo import ZoneInfo
from datetime import datetime
import os
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
import sys

# setting path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.core.services.timeband import assign_band  # adjust path if necessary
from src.core.models import TariffVersion, MeterReading  # adjust import path if necessary

DB_URL = os.environ.get("DATABASE_URL") or "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/energy"
engine = create_engine(DB_URL)
sess = Session(engine)

tv = sess.get(TariffVersion, 2)
canonical = tv.canonical_json
print("TARIFF TIMEZONE:", canonical.get("timezone"))
print("TIME_BANDS (sample):")
print(json.dumps(canonical.get("time_bands", [])[:10], indent=2))

rows = sess.execute(
    select(MeterReading).where(MeterReading.customer_id == 1).order_by(MeterReading.timestamp.asc()).limit(20)
).scalars().all()

print("\nSAMPLE READINGS (first 20):")
for r in rows:
    ts = r.timestamp
    tzname = canonical.get("timezone") or "Australia/Melbourne"
    LOCAL_TZ = ZoneInfo(tzname)
    # show both stored timestamp and converted-to-local
    stored = ts
    if getattr(ts, "tzinfo", None) is None:
        local_naive = ts
        local_aware = ts.replace(tzinfo=LOCAL_TZ)  # interpret stored as local walltime
    else:
        # ts aware -> convert to local tz
        local_aware = ts.astimezone(LOCAL_TZ)
        local_naive = local_aware.replace(tzinfo=None)
    band = assign_band(local_naive, canonical)
    print(f"id={r.id} stored={stored!r} tzinfo={getattr(stored,'tzinfo',None)} local_naive={local_naive!r} local_aware={local_aware!r} -> band={band!r} kwh={r.kwh_used}")
