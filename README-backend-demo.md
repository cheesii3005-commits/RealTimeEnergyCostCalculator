Demo steps (quick)
1. Start DB (Terminal 1, from docker/):
   cd docker && docker compose up -d db
2. Run backend locally (Terminal 2, from current/):
   cd current && .venv/bin/uvicorn main:app --reload --host 0.0.0.0 --port 8000
3. Load tariff (Terminal 1, from docker/):
   curl -sS -X POST "http://127.0.0.1:8000/upload-tariff" -H "Content-Type: application/json" --data-binary @../current/tariffs/shell/shell-united-energy-2024-04-01.json
4. Load sample meter data (Terminal 1, from current/):
   python3 src/data/load_sample_meter_data.py
5. Run smoke tests:
   ./scripts/smoke_calculate.sh
6. Optional pytest (current/src/):
   pytest -q