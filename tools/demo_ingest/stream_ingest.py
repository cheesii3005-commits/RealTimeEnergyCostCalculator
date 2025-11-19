#!/usr/bin/env python3
import csv
import time
import requests
import argparse
from datetime import datetime
import os
import json

DEFAULT_BASE = os.environ.get("DEMO_API_BASE", "http://127.0.0.1:8000")

def send_row(base, row):
    url = f"{base}/ingest/meter-reading"
    payload = {
        "customer_id": int(row.get("customer_id", 1)),   # default to 1 if absent
        "timestamp": row.get("timestamp"),
        "kwh": float(row.get("kwh") or row.get("usage") or row.get("kwh_used") or 0.0),
        "kva": float(row.get("kva")) if row.get("kva") else None
    }
    r = requests.post(url, json=payload, timeout=10)
    return r.status_code, r.text

def stream_csv(path, base, delay):
    with open(path, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            status, text = send_row(base, row)
            print("sent", row.get("timestamp"), "status", status)
            time.sleep(delay)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="CSV file path with header nmi,timestamp,kw,kwh,kva")
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--delay", type=float, default=5.0)
    args = parser.parse_args()
    stream_csv(args.csv, args.base, args.delay)
