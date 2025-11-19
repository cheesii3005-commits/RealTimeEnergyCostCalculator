#!/usr/bin/env python3
"""
Normalize meter CSV for demo ingest.

Usage:
  python tools/clean_csv_for_ingest.py \
    --in current/src/data/Sample\ Meter\ Data.csv \
    --out current/src/data/Sample\ Meter\ Data.cleaned.csv \
    --tz 'Australia/Melbourne' \
    --nmi-col NMI
"""
import csv, argparse, re
from datetime import datetime
import pandas as pd
import pytz

def normalize(col: str) -> str:
    return re.sub(r'[^a-z0-9]', '', col.lower())

def guess_columns(cols):
    norm = {c: normalize(c) for c in cols}
    # timestamp candidates
    ts = [c for c, n in norm.items() if any(tok in n for tok in ('readingdatetime','readingdate','datetime','timestamp','time','reading'))]
    usg = [c for c,n in norm.items() if any(tok in n for tok in ('eusage','usage','kwh','kwhused','eusagekwh'))]
    kva = [c for c,n in norm.items() if 'kva' in n or 'demand' in n]
    kw = [c for c,n in norm.items() if n=='kw' or n.endswith('kw')]
    return ts[0] if ts else None, (usg[0] if usg else None), (kva[0] if kva else None), (kw[0] if kw else None)

def parse_ts(val):
    # try a few common formats
    if val is None:
        return None
    s = str(val).strip()
    for fmt in ("%d/%m/%Y %H:%M:%S","%d/%m/%Y %H:%M","%Y-%m-%d %H:%M:%S","%Y-%m-%dT%H:%M:%S%z","%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt
        except Exception:
            continue
    # fallback to pandas parser
    try:
        return pd.to_datetime(s, dayfirst=True, utc=False)
    except Exception:
        return None

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--in", dest="infile", required=True)
    p.add_argument("--out", dest="outfile", required=True)
    p.add_argument("--tz", default="Australia/Melbourne")
    p.add_argument("--nmi-col", default="NMI")
    args = p.parse_args()

    df = pd.read_csv(args.infile, dtype=str, keep_default_na=False)
    if df.shape[0] == 0:
        raise SystemExit("Empty CSV")

    ts_col, usage_col, kva_col, kw_col = guess_columns(df.columns)
    print("guessed columns:", ts_col, usage_col, kva_col, kw_col)
    if not ts_col:
        raise SystemExit("Could not find timestamp column - please specify manually")

    # Build new df
    out_rows = []
    tz = pytz.timezone(args.tz)
    for idx, row in df.iterrows():
        raw_ts = row.get(ts_col)
        parsed = parse_ts(raw_ts)
        if parsed is None:
            # skip bad timestamp rows
            continue
        # localize if naive, else convert
        if parsed.tzinfo is None:
            parsed = tz.localize(parsed)
        else:
            parsed = parsed.astimezone(tz)
        iso = parsed.isoformat()

        # get usage numeric
        try:
            kwh = float(row.get(usage_col)) if usage_col else None
        except Exception:
            try:
                # remove commas
                kwh = float(str(row.get(usage_col)).replace(',',''))
            except Exception:
                kwh = None

        try:
            kva = float(row.get(kva_col)) if kva_col else None
        except Exception:
            kva = None

        try:
            kw = float(row.get(kw_col)) if kw_col else None
        except Exception:
            kw = None

        out_rows.append({
            "nmi": row.get(args.nmi_col) or row.get('NMI') or '',
            "timestamp": iso,
            "kw": kw,
            "kwh": kwh,
            "kva": kva
        })

    # write cleaned CSV
    out_fields = ["nmi","timestamp","kw","kwh","kva"]
    with open(args.outfile, "w", newline='', encoding='utf-8') as f:
        w=csv.DictWriter(f, fieldnames=out_fields)
        w.writeheader()
        for r in out_rows:
            w.writerow(r)

    print("Wrote", len(out_rows), "rows to", args.outfile)

if __name__ == "__main__":
    main()
