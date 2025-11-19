import csv
from datetime import datetime, timedelta

def gen_csv(path, nmi="TESTNMI123", start="2025-01-01T00:00:00+11:00", rows=100, interval_minutes=30):
    start_dt = datetime.fromisoformat(start)
    with open(path, "w", newline='') as f:
        w = csv.writer(f)
        w.writerow(["nmi","timestamp","kw","kwh","kva"])
        for i in range(rows):
            ts = start_dt + timedelta(minutes=interval_minutes * i)
            w.writerow([nmi, ts.isoformat(), 2.0, 1.0, 2.2])

if __name__ == "__main__":
    gen_csv("current/src/data/Demo Meter Data.csv", rows=100)
