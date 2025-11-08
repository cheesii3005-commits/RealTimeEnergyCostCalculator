import hashlib
from sqlalchemy import select
from ..models import MeterReading, TariffVersion
import json

def compute_checksum(db, customer_id: int, tariff_version_id: int, start, end) -> str:
    """
    Deterministic checksum: includes tariff canonical JSON (sorted keys)
    and all meter rows in the requested window (timestamp, kwh).
    """
    tv = db.get(TariffVersion, tariff_version_id)
    h = hashlib.sha256()
    h.update(str(tariff_version_id).encode("utf-8"))

    if tv and tv.canonical_json:
        # deterministic JSON representation for checksum
        try:
            canonical_bytes = json.dumps(tv.canonical_json, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode("utf-8")
        except Exception:
            canonical_bytes = repr(tv.canonical_json).encode("utf-8")
        h.update(canonical_bytes)

    rows = db.execute(
        select(MeterReading.timestamp, MeterReading.kwh_used)
        .where(MeterReading.customer_id == customer_id,
               MeterReading.timestamp >= start,
               MeterReading.timestamp < end)
        .order_by(MeterReading.timestamp.asc())
    ).all()

    for ts, kwh in rows:
        h.update(str(ts).encode("utf-8"))
        h.update(str(kwh).encode("utf-8"))

    h.update(str(start).encode("utf-8"))
    h.update(str(end).encode("utf-8"))

    return h.hexdigest()
