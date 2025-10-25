from zoneinfo import ZoneInfo
from datetime import datetime
from collections import Counter
import os, sys

# new dependency
import pandas as pd

from core.database import get_db
from core.models import MeterReading, TariffVersion
from core.services.timeband import assign_band

# CONFIG - update as needed
CUSTOMER_ID = 1
TARIFF_VERSION_ID = 2
START = datetime.fromisoformat("2023-01-01T00:00:00+11:00")
END   = datetime.fromisoformat("2023-12-31T23:59:59+11:00")

# default resample frequency (can be overridden with RESAMPLE_FREQ env var)
RESAMPLE_FREQ = os.getenv("RESAMPLE_FREQ", "1H")

LOCAL_TZ = ZoneInfo("Australia/Melbourne")


def to_local_naive(dt):
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(LOCAL_TZ).replace(tzinfo=None)
    return dt  # assume naive values are local wall time

def main():
    # get_db yields a session in FastAPI pattern; use next(...) to obtain Session
    db = next(get_db())

    # Basic DB sanity checks
    print("=== DB Sanity checks ===")
    # Tariff versions
    tv = db.get(TariffVersion, TARIFF_VERSION_ID)
    if tv is None:
        print(f"TariffVersion id={TARIFF_VERSION_ID} not found. Available TariffVersion ids:")
        for row in db.query(TariffVersion).limit(20):
            print("  id:", row.id, "tariff_code:", getattr(row, "tariff_code", None))
        return
    else:
        print(f"Using TariffVersion id={tv.id} (tariff_code={getattr(tv, 'tariff_code', None)})")
        print("time_bands keys:", [tb.get("id") for tb in (tv.canonical_json or {}).get("time_bands", [])])

    start_local = to_local_naive(START)
    end_local = to_local_naive(END)
    print(f"Querying MeterReading for customer {CUSTOMER_ID} between {start_local} and {end_local} (local naive)")

    readings = db.query(MeterReading) \
        .filter(MeterReading.customer_id == CUSTOMER_ID,
                MeterReading.timestamp >= start_local,
                MeterReading.timestamp < end_local) \
        .order_by(MeterReading.timestamp.asc()).all()

    print(f"Found {len(readings)} readings for customer {CUSTOMER_ID} in period {start_local}..{end_local}")

    if len(readings) == 0:
        # show some additional hints (min/max timestamps overall in DB)
        overall_min = db.query(MeterReading).order_by(MeterReading.timestamp.asc()).limit(1).all()
        overall_max = db.query(MeterReading).order_by(MeterReading.timestamp.desc()).limit(1).all()
        if overall_min:
            print("Earliest reading in DB:", overall_min[0].timestamp)
        if overall_max:
            print("Latest reading in DB:", overall_max[0].timestamp)
        print("Hint: If there are no readings for this customer/period, try a different customer_id or run the sample data loader.")
        return

    # build DataFrame and resample to reduce output
    rows = []
    for r in readings:
        rows.append({
            "timestamp": to_local_naive(r.timestamp),
            "kwh_used": float(r.kwh_used) if r.kwh_used is not None else None,
            "kva": float(r.kva) if getattr(r, "kva", None) is not None else None,
            "meter_id": getattr(r, "meter_id", None),
            "category": getattr(r, "category", None),
            "zone": getattr(r, "zone", None),
            "customer_id": getattr(r, "customer_id", None),
        })

    df = pd.DataFrame(rows)
    df = df.set_index("timestamp").sort_index()

    # perform resampling (mean for numeric; first for other fields)
    agg_map = {
        "kwh_used": "mean",
        "kva": "mean",
        "meter_id": "first",
        "category": "first",
        "zone": "first",
        "customer_id": "first",
    }

    resampled = df.resample(RESAMPLE_FREQ).agg(agg_map)
    # drop periods with no numeric data
    resampled = resampled.dropna(subset=["kwh_used"], how="all")

    print(f"Resampled from {len(df)} rows to {len(resampled)} rows using freq='{RESAMPLE_FREQ}'")

    # Count assignments
    c = Counter()
    sample = []
    for idx, row in resampled.iterrows():
        ts = idx  # already local naive timestamp
        band = assign_band(ts, tv.canonical_json or {}) or 'none'
        c[band] += 1

        if len(sample) < 200:
            sample.append((ts, band, float(row["kwh_used"]) if row["kwh_used"] is not None else None))

    print("\nCounts per band:")
    for band, ct in c.most_common():
        print(f"  {band}: {ct}")

    print("\nSample lines (first 50):")
    for ts, band, kwh in sample[:50]:
        print(ts, band, kwh)

if __name__ == "__main__":
    main()