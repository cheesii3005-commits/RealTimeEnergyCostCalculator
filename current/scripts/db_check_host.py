import os, psycopg2
url = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/energy")
conn = psycopg2.connect(url)
cur = conn.cursor()
for t in ("meter_reading", "meter_reading"):
    try:
        cur.execute(f"SELECT count(*) FROM {t}")
        print(t, cur.fetchone()[0])
    except Exception as e:
        print(t, "ERROR:", e)
cur.close(); conn.close()