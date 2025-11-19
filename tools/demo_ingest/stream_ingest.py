#!/usr/bin/env python3
"""
Stream a CSV file to the API endpoint /ingest/meter-reading.

Usage:
  python tools/demo_ingest/stream_ingest.py \
    --csv current/src/data/Sample\ Meter\ Data.cleaned.csv \
    --delay 5 \
    --customer-id 2 \
    --base http://127.0.0.1:8000 \
    --rebase-start "2023-01-08T00:00:00+10:00" \
    --limit 288
"""
import csv
import time
import requests
import argparse
import os
import logging
from typing import Optional, Tuple
from dateutil import parser as dtparser
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

DEFAULT_BASE = os.environ.get("DEMO_API_BASE", "http://127.0.0.1:8000")


def _normalize(col: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]", "", (col or "").lower())


def get_field_from_row(row: dict, candidates: list) -> Optional[str]:
    if not row:
        return None
    norm_map = {_normalize(k): k for k in row.keys()}  # mapping normalized -> original header
    for cand in candidates:
        cand_norm = _normalize(cand)
        if cand_norm in norm_map:
            return row.get(norm_map[cand_norm])
        for norm, orig in norm_map.items():
            if cand_norm in norm:
                return row.get(orig)
    return None


def build_payload_from_row(row: dict, customer_id: Optional[int] = None) -> Optional[Tuple[dict, datetime]]:
    raw_ts = get_field_from_row(row, ["timestamp", "readingdatetime", "readingdate", "date", "time"]) \
             or row.get("timestamp") or row.get("ReadingDateTime")
    raw_kwh = get_field_from_row(row, ["kwh", "eusagekwh", "e (usage kwh)", "usage", "energy"]) \
              or row.get("kwh") or row.get("E (Usage KWh)")
    raw_kva = get_field_from_row(row, ["kva", "kva_demand", "kva_dmd"]) or row.get("kva") or row.get("KVA")

    if not raw_ts:
        logger.debug("Skipping row with no timestamp: %r", row)
        return None

    try:
        dt = dtparser.parse(str(raw_ts))
    except Exception as e:
        logger.debug("Skipping row with invalid timestamp %r: %s", raw_ts, e)
        return None

    kwh_value = None
    kva_value = None
    try:
        if raw_kwh is not None and str(raw_kwh).strip() != "":
            kwh_value = float(str(raw_kwh).strip())
    except Exception:
        kwh_value = None

    try:
        if raw_kva is not None and str(raw_kva).strip() != "":
            kva_value = float(str(raw_kva).strip())
    except Exception:
        kva_value = None

    if kwh_value is None and kva_value is None:
        logger.debug("Skipping row with no numeric kwh/kva: %r", row)
        return None

    payload = {"timestamp": dt, "kwh": kwh_value}
    if kva_value is not None:
        payload["kva"] = kva_value
    if customer_id is not None:
        payload["customer_id"] = int(customer_id)

    return payload, dt


def send_row(base: str, payload: dict, ts_iso: str, timeout: float = 10.0) -> Tuple[int, str]:
    url = base.rstrip("/") + "/ingest/meter-reading"
    try:
        r = requests.post(url, json=payload, timeout=timeout)
        status = r.status_code
        text = (r.text or "")[:1000]
        logger.info("sent %s status %s", ts_iso, status)
        return status, text
    except Exception as e:
        logger.exception("Failed to POST reading %s: %s", ts_iso, e)
        time.sleep(1.0)
        try:
            r = requests.post(url, json=payload, timeout=timeout)
            logger.info("retry sent %s status %s", ts_iso, r.status_code)
            return r.status_code, (r.text or "")[:1000]
        except Exception as e2:
            logger.exception("Retry failed for %s: %s", ts_iso, e2)
            return 0, str(e2)


def stream_csv(path: str, base: str, delay: float, customer_id: Optional[int] = None,
               rebase_start: Optional[str] = None, shift_days: Optional[int] = None, limit: Optional[int] = None) -> None:
    if not os.path.exists(path):
        logger.error("CSV not found: %s", path)
        return

    # Pre-scan first valid timestamp to compute rebase delta if requested
    first_ts = None
    with open(path, newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            res = build_payload_from_row(row, customer_id=None)
            if res:
                _, first_ts = res
                break

    delta = None
    if rebase_start and first_ts:
        try:
            desired = dtparser.parse(rebase_start)
            delta = desired - first_ts
            logger.info("Rebasing: first CSV ts %s -> desired start %s (delta %s)", first_ts.isoformat(), desired.isoformat(), delta)
        except Exception as e:
            logger.error("Invalid rebase_start value: %s (%s)", rebase_start, e)
            delta = None
    elif shift_days is not None:
        delta = timedelta(days=int(shift_days))
        logger.info("Shifting all rows by %s days", shift_days)

    # Stream rows applying delta if present
    with open(path, newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        sent = 0
        for row in reader:
            if limit and sent >= int(limit):
                logger.info("Reached limit (%s) — stopping", limit)
                break
            built = build_payload_from_row(row, customer_id=customer_id)
            if not built:
                time.sleep(delay)
                continue
            payload, dt_orig = built

            # if delta present, apply and produce new timestamp
            dt_to_send = dt_orig
            if delta:
                dt_to_send = dt_orig + delta

            # convert to ISO with offset if tz-aware otherwise as isoformat
            try:
                ts_iso = dt_to_send.isoformat()
            except Exception:
                ts_iso = str(dt_to_send)

            # create JSONable payload
            send_payload = dict(payload)
            send_payload["timestamp"] = ts_iso

            status, text = send_row(base, send_payload, ts_iso)
            print("sent", ts_iso, "status", status)
            sent += 1
            time.sleep(delay)
            


def main() -> None:
    parser = argparse.ArgumentParser(description="Stream a CSV to the demo ingest API.")
    parser.add_argument("--csv", required=True, help="CSV file path with header timestamps and usage columns")
    parser.add_argument("--base", default=DEFAULT_BASE, help="API base URL")
    parser.add_argument("--delay", type=float, default=5.0, help="Seconds to wait between rows")
    parser.add_argument("--customer-id", type=int, default=None, help="Customer id to attach readings to")
    parser.add_argument("--rebase-start", type=str, default=None, help="Rebase first CSV timestamp to this datetime (ISO)")
    parser.add_argument("--shift-days", type=int, default=None, help="Shift all rows by N days (integer)")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of rows to stream")
    args = parser.parse_args()

    logger.info("Starting stream: csv=%s base=%s delay=%s customer_id=%s rebase_start=%s shift_days=%s limit=%s",
                args.csv, args.base, args.delay, args.customer_id, args.rebase_start, args.shift_days, args.limit)
    stream_csv(args.csv, args.base, args.delay, customer_id=args.customer_id,
               rebase_start=args.rebase_start, shift_days=args.shift_days, limit=args.limit)


if __name__ == "__main__":
    main()
